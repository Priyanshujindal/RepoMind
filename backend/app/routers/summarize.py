import asyncio
import logging
import os
import time
from collections import OrderedDict
from contextlib import contextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..firebase_auth import get_current_user
from ..services.token_storage import get_user_github_token
from ..services.github_service import (
    parse_repo_url,
    check_repo_visibility,
    check_repo_with_token,
    list_repo_branches,
)
from ..ingestion.service import clone_repo, get_repo_files, get_repo_structure, cleanup_repo
from ..security.report import build_security_report
from ..services.summarizer_service import generate_summary
from ..services.vector_memory_service import store_analysis
from ..graph.graph_builder import build_graph_for_repo
from ..jobs.queue import job_queue
from ..jobs.models import JobStatus

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Summarize"])

GRAPH_OUTPUT_DIR = Path(os.environ.get("GRAPH_OUTPUT_DIR", "./graph_output"))
GRAPH_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Fire-and-forget embedding tasks need a live reference somewhere, or
# asyncio is free to garbage-collect them mid-run — this set is that
# reference. Entries remove themselves via the done callback, so it never
# grows unbounded.
_background_tasks: set[asyncio.Task] = set()


@contextmanager
def _timed(label: str, timings: OrderedDict):
    """Profiling instrumentation for `_run_summarize_job` — records wall-clock
    duration of each real stage into *timings* so a full breakdown can be
    printed once at the end of the job."""
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        timings[label] = elapsed
        logger.info("[timing] %s took %.2fs", label, elapsed)


def _log_timing_breakdown(job_id: str, timings: OrderedDict) -> None:
    """Print a structured breakdown table to the log at the end of a job."""
    total = sum(timings.values())
    lines = [f"\n{'='*60}", f"  TIMING BREAKDOWN — job {job_id}", f"{'='*60}"]
    for label, elapsed in timings.items():
        pct = (elapsed / total * 100) if total else 0
        bar = "█" * int(pct / 2)
        lines.append(f"  {label:<30s}  {elapsed:7.2f}s  ({pct:5.1f}%)  {bar}")
    lines.append(f"{'─'*60}")
    lines.append(f"  {'TOTAL':<30s}  {total:7.2f}s")
    lines.append(f"{'='*60}")
    logger.info("\n".join(lines))


def _run_in_background(coro) -> None:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


async def _store_analysis_background(owner, repo, job_id, files, result, graph) -> None:
    """
    Runs store_analysis (blocking: loads/uses the sentence-transformers
    model on CPU) in a worker thread, off the event loop. Fired without
    awaiting it from the job path, so job completion — and every other
    request the event loop is serving, including /cluster and /graph —
    doesn't wait on embedding to finish.
    """
    try:
        await asyncio.to_thread(store_analysis, owner, repo, job_id, files, result, graph)
    except Exception:
        logger.exception("Vector memory storage failed for %s/%s (job %s)", owner, repo, job_id)


class SummarizeRequest(BaseModel):
    repo_url: str
    branch: str | None = None


async def _run_summarize_job(
    job_id: str,
    repo_url: str,
    owner: str,
    repo: str,
    token: str | None,
    branch: str | None = None,
) -> dict:
    """
    The actual heavy work: clone, walk, build graph, summarize, clean up.

    This is what runs inside the job queue instead of inline in the route
    handler — see app/jobs/queue.py for why that split matters. `job_id` is
    passed in by `InMemoryJobQueue._run()` (the queue generates it before
    scheduling this coroutine) so the graph file can be named to match what
    `routers/graph.py` looks up later.
    """
    timings: OrderedDict[str, float] = OrderedDict()
    repo_path = None
    try:
        # clone_repo is a blocking call (GitPython subprocess) — run it in
        # a worker thread so it doesn't freeze the event loop for other
        # requests while the clone runs.
        with _timed("repo clone", timings):
            repo_path = await asyncio.to_thread(clone_repo, repo_url, token, branch)

        graph_output_path = GRAPH_OUTPUT_DIR / f"{job_id}.json"

        with _timed("file ingestion", timings):
            files = get_repo_files(repo_path)
            repo_structure = get_repo_structure(repo_path)

        if not files:
            # Still need the graph even for empty repos (the graph file is
            # looked up by job_id in routers/graph.py later).
            with _timed("graph build", timings):
                await build_graph_for_repo(repo_path, str(graph_output_path))
            return {
                "owner": owner,
                "repo": repo,
                "motive": "No supported source files found in this repository.",
                "narrative": "No supported source files found in this repository.",
                "tech_stack": [],
                "key_files": [],
                "architecture": "",
                "entry_points": [],
                "notable_patterns": [],
                "potential_issues": [],
                "structure": repo_structure,
                "file_tree": [],
                "all_files": [],
                "files_analyzed": 0,
                "security": {
                    "secrets_found": [],
                    "dependency_vulnerabilities": [],
                    "python_static_findings": [],
                    "js_static_findings": [],
                    "js_static_findings_disclaimer": "Best-effort pattern matching, not a full static analysis.",
                },
            }

        # ── Concurrent stage: graph build ‖ LLM summary ‖ security report ──
        #
        # Dependency analysis (why this is safe):
        #   - graph build:     reads repo_path only — its own walk_repo() is
        #                      independent of `files`.
        #   - LLM summary:     reads `files` (from file ingestion above).
        #   - security report: reads `files` + `repo_path` (Bandit needs the
        #                      cloned directory still on disk).
        #   - None of the three writes to `files` or `repo_path`.
        #   - cleanup_repo runs in the finally block AFTER all three finish,
        #     so Bandit's subprocess always has the directory available.
        #
        # Before this change, graph build (the biggest bottleneck at ~5s)
        # ran sequentially before the LLM+security gather.  Now all three
        # overlap, saving ~4s of wall time on a representative repo.

        async def _graph_stage():
            with _timed("graph build", timings):
                return await build_graph_for_repo(repo_path, str(graph_output_path))

        async def _summary_stage():
            with _timed("LLM summary generation", timings):
                return await generate_summary(owner, repo, files)

        async def _security_stage():
            try:
                with _timed("security report (total)", timings):
                    return await build_security_report(repo_path, files, timings)
            except Exception:
                logger.exception("Security report failed for %s/%s (job %s)", owner, repo, job_id)
                return {
                    "secrets_found": [],
                    "dependency_vulnerabilities": [],
                    "python_static_findings": [],
                    "js_static_findings": [],
                    "js_static_findings_disclaimer": "Best-effort pattern matching, not a full static analysis.",
                }

        graph, result, security = await asyncio.gather(
            _graph_stage(), _summary_stage(), _security_stage(),
        )
        result["structure"] = repo_structure or result.get("structure", "")
        result["security"] = security
        if branch:
            result["branch"] = branch

        # Automatic post-job step, not a separate endpoint the user has to
        # call — fired in the background (see _store_analysis_background)
        # rather than awaited, so it never blocks job completion or the
        # event loop other requests (e.g. /cluster, /graph) are relying on.
        _run_in_background(_store_analysis_background(owner, repo, job_id, files, result, graph))

        return result
    finally:
        _log_timing_breakdown(job_id, timings)
        if repo_path:
            cleanup_repo(repo_path)


@router.get("/branches")
async def get_repo_branches(
    repo_url: str = Query(...),
    user: dict = Depends(get_current_user),
):
    """Return available branches and default branch for a GitHub repository."""
    try:
        owner, repo = parse_repo_url(repo_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    token, _, connected = get_user_github_token(user["uid"])
    return await list_repo_branches(owner, repo, token if connected else None)


@router.post("/summarize")
async def summarize_repo(
    body: SummarizeRequest,
    user: dict = Depends(get_current_user),
):
    """
    Kick off repository analysis.

    Does the fast checks (URL parsing, visibility, token lookup) inline —
    those are quick API calls, not worth queuing. The slow part (clone +
    walk + LLM call) is submitted as a background job; this endpoint
    returns a job_id immediately instead of holding the connection open
    for the full duration. Poll GET /summarize/{job_id} for the result.
    """
    try:
        owner, repo = parse_repo_url(body.repo_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    stored_token, _, connected = get_user_github_token(user["uid"])
    active_token = stored_token if connected and stored_token else None

    visibility = await check_repo_visibility(owner, repo, token=active_token)
    token = active_token

    if visibility == "public":
        logger.info(f"Public repo: {owner}/{repo}")
    else:
        logger.info(f"Repo {owner}/{repo} is {visibility}, checking for user's GitHub token")
        if not token:
            return {
                "error": "private_repo",
                "message": "This repository is private or not found. Connect your GitHub account or enter a GitHub Personal Access Token (PAT) to analyze private repositories.",
            }

        access = await check_repo_with_token(owner, repo, token)
        if access == "unauthorized":
            return {
                "error": "token_error",
                "message": "Your GitHub authorization has expired or was revoked. Please reconnect GitHub.",
            }
        elif access == "not_found":
            raise HTTPException(
                status_code=404,
                detail=f"Repository {owner}/{repo} not found. Check the URL and ensure you have access.",
            )
        elif access == "forbidden":
            return {
                "error": "forbidden",
                "message": "Your GitHub account doesn't have access to this repository.",
            }

    job_id = job_queue.submit(_run_summarize_job, body.repo_url, owner, repo, token, body.branch)
    return {"job_id": job_id, "status": JobStatus.PENDING.value}


@router.get("/summarize/{job_id}")
async def get_summarize_job(job_id: str, user: dict = Depends(get_current_user)):
    """Poll for job status/result. Frontend should call this every 1-2s until status is 'done' or 'error'."""
    job = job_queue.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    response = {"job_id": job.id, "status": job.status.value}
    if job.status == JobStatus.DONE:
        response["result"] = job.result
    elif job.status == JobStatus.ERROR:
        response["error"] = job.error
    return response
