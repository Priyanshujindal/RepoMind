"""
app/routers/graph.py

Serves graph data to the frontend explorer:
  GET /graph/{job_id}                 -> full node-link graph JSON
  GET /graph/{job_id}/node?path=...   -> node attrs + neighborhood evidence
                                          sentences + directly connected nodes
  GET /graph/{job_id}/file?path=...   -> raw file content (for code display)
"""

import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import httpx
import networkx as nx
from fastapi import APIRouter, Depends, HTTPException, Query

# NOTE: adjust this one line if your actual dependency function in
# firebase_auth.py has a different name (e.g. verify_token) - open
# app/firebase_auth.py and confirm before running.
from ..firebase_auth import get_current_user

from ..graph.graph_builder import build_cluster_view, load_graph
from ..graph.traversal import describe_node_neighborhood
from ..security.secret_scanner import redact_secrets
from ..services.token_storage import get_user_github_token
from ..jobs.queue import job_queue

router = APIRouter(prefix="/graph", tags=["graph"])

GRAPH_OUTPUT_DIR = Path(os.environ.get("GRAPH_OUTPUT_DIR", "./graph_output"))
GRAPH_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _graph_path_for_job(job_id: str) -> Path:
    return GRAPH_OUTPUT_DIR / f"{job_id}.json"


@lru_cache(maxsize=32)
def _load_cached_graph(job_id: str) -> nx.MultiDiGraph:
    """
    Cache the loaded graph per job_id.

    Drilling into folders in the frontend graph explorer fires a `/cluster`
    request per click — without this, each one would re-read and re-parse
    graph_output/{job_id}.json from disk. Keyed only by job_id because a
    job's graph file is written once when the summarize job finishes and
    never modified after — there's no staleness to guard against, just
    repeat-read cost to avoid. `maxsize` bounds memory across many different
    repos analyzed over the process's lifetime; lru_cache evicts the
    least-recently-used job once the cap is hit.
    """
    return load_graph(str(_graph_path_for_job(job_id)))


def _load_job_or_404(job_id: str):
    job = job_queue.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


def _load_graph_or_404(job_id: str) -> nx.MultiDiGraph:
    if not _graph_path_for_job(job_id).exists():
        raise HTTPException(status_code=404, detail="Graph not built for this job yet")
    return _load_cached_graph(job_id)


@router.get("/{job_id}")
async def get_graph(job_id: str, user=Depends(get_current_user)):
    """Full node-link graph for building the folder tree client-side."""
    graph = _load_graph_or_404(job_id)

    return {
        "nodes": [{"id": n, **attrs} for n, attrs in graph.nodes(data=True)],
        "edges": [
            {"source": s, "target": t, "relation": d.get("relation"), **{k: v for k, v in d.items() if k != "relation"}}
            for s, t, d in graph.edges(data=True)
        ],
    }


@router.get("/{job_id}/cluster")
async def get_cluster_view(job_id: str, path: str = Query(""), user=Depends(get_current_user)):
    """
    Aggregated view of one folder level — child folders collapsed into a
    single cluster node each, files at this level left as individual leaf
    nodes. `path` is the folder being drilled into (empty = root level).
    This is what the frontend graph explorer renders, instead of ever
    fetching the full node/edge list.
    """
    graph = _load_graph_or_404(job_id)
    return build_cluster_view(graph, prefix=path)


@router.get("/{job_id}/node")
async def get_node_detail(job_id: str, path: str = Query(...), user=Depends(get_current_user)):
    """
    Node attrs + plain-language neighborhood sentences (from traversal.py)
    + a compact list of directly connected nodes, for the detail panel
    shown when a user clicks a file in the folder tree.
    """
    graph = _load_graph_or_404(job_id)
    if path not in graph.nodes:
        raise HTTPException(status_code=404, detail=f"No node for path '{path}'")

    sentences = describe_node_neighborhood(graph, path)

    connections = []
    for _, target, data in graph.out_edges(path, data=True):
        connections.append({"direction": "out", "node": target, "relation": data.get("relation")})
    for source, _, data in graph.in_edges(path, data=True):
        connections.append({"direction": "in", "node": source, "relation": data.get("relation")})

    return {
        "path": path,
        "attrs": dict(graph.nodes[path]),
        "evidence": sentences,
        "connections": connections,
    }


@router.get("/{job_id}/file")
async def get_file_content(
    job_id: str,
    path: str = Query(...),
    repo: str | None = Query(None),
    branch: str | None = Query(None),
    user=Depends(get_current_user),
):
    """
    Fetches the raw source of a file for code display. Repos aren't kept
    on disk after processing, so this re-fetches from the GitHub API
    rather than reading local disk - works for both public repos and
    private ones the user has connected.
    """
    job = job_queue.get_job(job_id)
    job_result = (job.result or {}) if (job and hasattr(job, "result")) else {}
    repo_full_name = job_result.get("repo") or repo
    target_branch = job_result.get("branch") or branch
    if not repo_full_name:
        raise HTTPException(status_code=404, detail="Job not found and no repo provided")

    token, _, connected = get_user_github_token(user["uid"])
    headers = {"Accept": "application/vnd.github.raw+json"}
    if connected and token:
        headers["Authorization"] = f"token {token}"  # matches the scheme used elsewhere in github_oauth.py

    encoded_path = quote(path.lstrip("/"), safe="/")
    params = {"ref": target_branch} if target_branch else None
    async with httpx.AsyncClient() as client:
        res = await client.get(
            f"https://api.github.com/repos/{repo_full_name}/contents/{encoded_path}",
            headers=headers,
            params=params,
        )

    if res.status_code == 404:
        raise HTTPException(status_code=404, detail="File not found in repo")
    if res.status_code != 200:
        raise HTTPException(status_code=502, detail=f"GitHub API returned {res.status_code}")

    return {"path": path, "content": redact_secrets(res.text)}