"""
app/routers/chat.py

  POST /chat/{job_id}   -> hybrid RAG chat over a completed summarize job.

Retrieval merges two sources:
  1. Semantic search over the job's vector collection (vector_memory_service).
  2. Graph traversal: if the question mentions a file by name, pull that
     node's neighborhood evidence sentences too (traversal.py) — same
     evidence format store_analysis() already embeds, not a new one.

Both are already redacted before they ever reached the vector store or the
graph (Task A) — the prompt also carries a second-layer instruction not to
repeat secret-shaped evidence even so.
"""
import logging
import os
import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..firebase_auth import get_current_user
from ..graph.graph_builder import load_graph
from ..graph.traversal import describe_node_neighborhood, most_connected_nodes
from ..jobs.models import JobStatus
from ..jobs.queue import job_queue
from ..llm.factory import get_llm_provider
from ..services.vector_memory_service import query_repo

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])

GRAPH_OUTPUT_DIR = Path(os.environ.get("GRAPH_OUTPUT_DIR", "./graph_output"))

# How many graph nodes a single question can match against — a question
# mentioning a very common substring (e.g. "index") could otherwise pull in
# far more nodes' evidence than is useful context.
MAX_GRAPH_NODE_MATCHES = 5

# Substring triggers (case-insensitive) that mark a question as an
# improvement/architecture question, routing it through the extra
# structural-signal path. A keyword list is deliberate here — no ML
# classifier is warranted for this.
_ARCHITECTURE_KEYWORDS = (
    "improve", "better", "architecture", "architectural", "scale", "scaling",
    "scalable", "refactor", "technical debt", "concurrency", "concurrent",
    "microservice", "monolith", "performance", "bottleneck", "decouple",
    "coupling", "maintainab", "restructure", "redesign", "async",
)

# Queue/worker libraries whose presence (as an import) signals the repo is
# already async-capable. Kept as whole-token matches so `rq` doesn't match
# inside unrelated identifiers.
_QUEUE_LIBRARIES = ("celery", "redis", "rq", "kombu", "bullmq", "bee-queue")

# How many top coupled files to surface as a signal.
TOP_COUPLED_FILES = 5

# Cap on how much of a single file's content gets inlined into the evidence
# block when a question names a specific file — keeps a huge source file
# from blowing up the LLM prompt.
MAX_FULL_FILE_CHARS = 8000


def _is_architecture_question(question: str) -> bool:
    q = question.lower()
    return any(keyword in q for keyword in _ARCHITECTURE_KEYWORDS)


class ChatRequest(BaseModel):
    question: str


def _load_done_job_or_404(job_id: str):
    job = job_queue.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status != JobStatus.DONE or not job.result:
        raise HTTPException(status_code=409, detail="Analysis for this job isn't complete yet")
    return job


def _graph_path_for_job(job_id: str) -> Path:
    return GRAPH_OUTPUT_DIR / f"{job_id}.json"


def _matching_graph_nodes(graph, question: str) -> list[str]:
    """Simple substring match of the question against node ids (file paths) and their basenames."""
    q_lower = question.lower()
    matches = []
    for node_id in graph.nodes():
        basename = Path(node_id).name.lower()
        if node_id.lower() in q_lower or (basename and basename in q_lower):
            matches.append(node_id)
        if len(matches) >= MAX_GRAPH_NODE_MATCHES:
            break
    return matches


def _gather_graph_evidence(job_id: str, question: str) -> list[dict]:
    graph_path = _graph_path_for_job(job_id)
    if not graph_path.exists():
        return []

    try:
        graph = load_graph(str(graph_path))
    except Exception:
        logger.exception("Failed to load graph for job %s", job_id)
        return []

    hits = []
    for node_id in _matching_graph_nodes(graph, question):
        sentences = describe_node_neighborhood(graph, node_id)
        if sentences:
            hits.append({"path": node_id, "chunk_type": "graph", "text": " ".join(sentences)})
    return hits


def _matching_files(all_files: list[dict], question: str) -> list[dict]:
    """Same substring-match approach as `_matching_graph_nodes`, applied to
    the job's stored file list so a question naming a file (e.g. "router.py")
    can be resolved to its actual (redacted) content."""
    q_lower = question.lower()
    matches = []
    for f in all_files:
        path = f.get("path") or ""
        if not path:
            continue
        basename = Path(path).name.lower()
        if path.lower() in q_lower or (basename and basename in q_lower):
            matches.append(f)
        if len(matches) >= MAX_GRAPH_NODE_MATCHES:
            break
    return matches


def _gather_full_file_evidence(all_files: list[dict], question: str) -> list[dict]:
    """When the question names a specific file, pull its actual (already
    redacted per Task A) content so the LLM can reason about real code, not
    just graph metadata. Truncated for very large files."""
    hits = []
    for f in _matching_files(all_files, question):
        path = f["path"]
        content = f.get("content") or ""
        truncated = len(content) > MAX_FULL_FILE_CHARS
        snippet = content[:MAX_FULL_FILE_CHARS]
        if truncated:
            text = f"Full content of {path} (truncated to first {MAX_FULL_FILE_CHARS} characters):\n{snippet}"
        else:
            text = f"Full content of {path}:\n{snippet}"
        hits.append({"path": path, "chunk_type": "full_source", "text": text})
    return hits


def _gather_semantic_evidence(owner: str, repo: str, question: str) -> list[dict]:
    try:
        raw_hits = query_repo(owner, repo, question)
    except Exception:
        logger.exception("Semantic search failed for %s/%s", owner, repo)
        return []

    hits = []
    for hit in raw_hits:
        meta = hit.get("metadata") or {}
        path = meta.get("file_path") or ""
        hits.append({"path": path, "chunk_type": meta.get("chunk_type", "semantic"), "text": hit.get("document", "")})
    return hits


def _merge_evidence(semantic_hits: list[dict], graph_hits: list[dict]) -> list[dict]:
    """Merge both retrieval result sets, deduping by path — first occurrence wins."""
    merged = []
    seen_paths: set[str] = set()

    for hit in semantic_hits + graph_hits:
        key = hit["path"] or hit["text"]
        if key in seen_paths:
            continue
        seen_paths.add(key)
        merged.append(hit)

    return merged


def _build_evidence_block(evidence: list[dict]) -> str:
    if not evidence:
        return ""
    lines = [f"[{item['chunk_type']}] {item['path']}: {item['text']}" for item in evidence]
    return "\n".join(lines)


def _detect_queue_libraries(all_files: list[dict]) -> list[str]:
    """
    Scan stored (already-redacted) file content for imports of known
    queue/worker libraries. Restricted to import-ish lines and matched on
    whole tokens so short names like `rq` don't hit unrelated identifiers.
    """
    patterns = {
        lib: re.compile(r"(?<![\w-])" + re.escape(lib) + r"(?![\w-])", re.IGNORECASE)
        for lib in _QUEUE_LIBRARIES
    }
    found: set[str] = set()

    for f in all_files:
        content = f.get("content") or ""
        for line in content.splitlines():
            lowered = line.lower()
            if "import" not in lowered and "require" not in lowered and "from" not in lowered:
                continue
            for lib, pattern in patterns.items():
                if lib not in found and pattern.search(line):
                    found.add(lib)
        if len(found) == len(_QUEUE_LIBRARIES):
            break

    return sorted(found)


def _compute_architecture_signals(job_id: str, result: dict) -> dict:
    """
    Real, computed signals for the architecture path (not generic advice):
      - api_route_count / route_files: from per-file `api_routes` node attrs
        (attached in graph_builder) — works even for backend-only repos.
      - queue_libraries: import-keyword scan of stored file content.
      - coupling: top files by graph degree, reusing most_connected_nodes().
    """
    api_route_count = 0
    route_files: dict[str, int] = {}
    coupling: list[tuple[str, int]] = []

    graph_path = _graph_path_for_job(job_id)
    if graph_path.exists():
        try:
            graph = load_graph(str(graph_path))
            for node_id, attrs in graph.nodes(data=True):
                node_routes = attrs.get("api_routes") or []
                if node_routes:
                    route_files[node_id] = len(node_routes)
                    api_route_count += len(node_routes)
            coupling = most_connected_nodes(graph, TOP_COUPLED_FILES)
        except Exception:
            logger.exception("Failed to compute graph signals for job %s", job_id)

    queue_libraries = _detect_queue_libraries(result.get("all_files") or [])

    return {
        "api_route_count": api_route_count,
        "route_files": route_files,
        "queue_libraries": queue_libraries,
        "coupling": coupling,
    }


def _format_signals_block(signals: dict) -> str:
    lines = []

    route_count = signals["api_route_count"]
    route_files = signals["route_files"]
    if route_count == 0:
        lines.append("- API routes: 0 detected in the parsed code.")
    else:
        top = sorted(route_files.items(), key=lambda kv: kv[1], reverse=True)
        concentration = "; ".join(f"{path} ({count})" for path, count in top)
        lines.append(
            f"- API routes: {route_count} total, defined across {len(route_files)} file(s). "
            f"Routes per file: {concentration}."
        )

    if signals["queue_libraries"]:
        lines.append(
            f"- Queue/worker library detected (repo is async-capable): "
            f"{', '.join(signals['queue_libraries'])}."
        )
    else:
        lines.append(
            "- Queue/worker library detected: none "
            f"(searched imports for: {', '.join(_QUEUE_LIBRARIES)})."
        )

    if signals["coupling"]:
        coupling_str = "; ".join(f"{node} (degree {deg})" for node, deg in signals["coupling"])
        lines.append(f"- Most-connected files by graph degree: {coupling_str}.")
    else:
        lines.append("- File coupling: no graph available to measure.")

    return "\n".join(lines)


@router.post("/{job_id}")
async def chat(job_id: str, body: ChatRequest, user: dict = Depends(get_current_user)):
    question = (body.question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="question is required")

    job = _load_done_job_or_404(job_id)
    owner = job.result.get("owner")
    repo = job.result.get("repo")
    if not owner or not repo:
        raise HTTPException(status_code=500, detail="Job result has no associated owner/repo")

    full_file_hits = _gather_full_file_evidence(job.result.get("all_files") or [], question)
    semantic_hits = _gather_semantic_evidence(owner, repo, question)
    graph_hits = _gather_graph_evidence(job_id, question)
    
    # Prepend repository summary details as baseline evidence so the LLM always has overview context
    summary_evidence = [
        {"path": "", "chunk_type": "summary", "text": f"Motive (why this project exists): {job.result.get('motive', '')}"},
        {"path": "", "chunk_type": "summary", "text": f"Narrative (how the code is structured): {job.result.get('narrative', '')}"},
        {"path": "", "chunk_type": "summary", "text": f"Architecture: {job.result.get('architecture', '')}"},
        {"path": "", "chunk_type": "summary", "text": f"Tech Stack: {', '.join(job.result.get('tech_stack', []))}"},
    ]

    # full_file_hits first: `_merge_evidence` keeps the first occurrence per
    # path, so a named file's full source wins over its graph/semantic
    # snippet rather than duplicating both in the evidence block.
    evidence = _merge_evidence(summary_evidence + full_file_hits + semantic_hits, graph_hits)
    evidence_block = _build_evidence_block(evidence)

    try:
        provider = get_llm_provider()
    except Exception as e:
        logger.error(f"Chat failed: LLM provider not available: {e}")
        raise HTTPException(
            status_code=400,
            detail="Gemini API Key is not configured on the backend. Please add GEMINI_API_KEY to your environment variables to enable chat."
        )

    try:
        if _is_architecture_question(question):
            signals = _compute_architecture_signals(job_id, job.result)
            signals_block = _format_signals_block(signals)
            answer = await provider.chat_architecture(question, evidence_block, signals_block)
        else:
            answer = await provider.chat(question, evidence_block)
    except Exception as e:
        logger.error(f"LLM model generation failed: {e}")
        err_msg = str(e).lower()
        if "quota" in err_msg or "429" in err_msg or "rate" in err_msg:
            fallback_answer = (
                "⚠️ **[Local Offline Fallback Mode (Gemini Free Tier Quota Exceeded)]**\n\n"
                "Your Gemini API Key has hit its free-tier rate limit or quota. Here is the relevant code and graph evidence retrieved locally from the repository to help you:\n\n"
            )
            if evidence:
                fallback_answer += "### Code Excerpts & Graph Evidence:\n"
                for item in evidence[:3]:
                    path_str = f"`{item['path']}`" if item['path'] else "General Summary"
                    fallback_answer += f"- **[{item['chunk_type'].upper()}]** {path_str}:\n  ```\n  {item['text'][:350]}...\n  ```\n"
            else:
                fallback_answer += "No matching code excerpts were found in the active workspace for this question.\n"
            
            return {
                "answer": fallback_answer,
                "sources": [{"path": item["path"], "chunk_type": item["chunk_type"]} for item in evidence if item["path"]]
            }
        
        raise HTTPException(
            status_code=400,
            detail=f"Gemini API call failed: {str(e)}. Please check your GEMINI_API_KEY and API status."
        )

    sources = [{"path": item["path"], "chunk_type": item["chunk_type"]} for item in evidence if item["path"]]

    return {"answer": answer, "sources": sources}
