"""
Persistent, per-repo vector memory for completed summarize jobs.

Every analyzed repo gets its OWN Chroma collection (never a shared
collection filtered by a repo_id field) — a dedicated collection makes
isolation structural. There's no query path that could leak Repo A's
chunks into a query meant for Repo B, because there's no shared table to
mis-filter in the first place.

Collection name is derived deterministically from owner/repo (not job_id),
so re-analyzing the same repo reuses its existing collection instead of
creating a duplicate. Embeddings use a local sentence-transformers model
(no API key, no per-call cost, runs on CPU) via Chroma's built-in wrapper.
"""
import hashlib
import logging
import re
import time
from pathlib import Path

import networkx as nx

from ..config import settings
from ..graph.traversal import describe_node_neighborhood
from ..security.secret_scanner import redact_secrets

logger = logging.getLogger(__name__)

_EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"

_client = None
_embedding_fn = None


def _get_client():
    global _client
    if _client is None:
        import chromadb

        persist_dir = Path(settings.CHROMA_PERSIST_DIR)
        persist_dir.mkdir(parents=True, exist_ok=True)
        _client = chromadb.PersistentClient(path=str(persist_dir))
    return _client


def _get_embedding_function():
    global _embedding_fn
    if _embedding_fn is None:
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

        _embedding_fn = SentenceTransformerEmbeddingFunction(model_name=_EMBEDDING_MODEL_NAME)
    return _embedding_fn


def collection_name_for_repo(owner: str, repo: str) -> str:
    """
    Deterministic, Chroma-safe collection name for owner/repo.

    Chroma collection names must be 3-63 chars, using only [a-zA-Z0-9._-],
    and must start/end with an alphanumeric. Sanitizing here (rather than
    trusting owner/repo to already be clean) is what makes this safe to
    call with real GitHub names, which can contain dots or mixed case.
    """
    raw = f"repo_{owner}_{repo}".lower()
    sanitized = re.sub(r"[^a-z0-9._-]", "_", raw)
    sanitized = sanitized.strip("._-") or "repo"

    if len(sanitized) > 63:
        # Hash the overflow instead of blind-truncating, so two long names
        # that only differ near the end don't collide on the same collection.
        digest = hashlib.sha1(sanitized.encode()).hexdigest()[:8]
        sanitized = f"{sanitized[:54]}_{digest}"

    if len(sanitized) < 3:
        sanitized = f"{sanitized}_repo"[:63]

    return sanitized


def _get_or_create_collection(owner: str, repo: str):
    client = _get_client()
    name = collection_name_for_repo(owner, repo)
    return client.get_or_create_collection(name=name, embedding_function=_get_embedding_function())


def _chunk_text(text: str, max_chars: int = 800) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        paragraphs = [text]

    chunks = []
    for para in paragraphs:
        if len(para) <= max_chars:
            chunks.append(para)
        else:
            for i in range(0, len(para), max_chars):
                chunks.append(para[i : i + max_chars])
    return chunks


def store_analysis(
    owner: str,
    repo: str,
    job_id: str,
    files: list[dict],
    result: dict,
    graph: nx.MultiDiGraph | None,
) -> None:
    """
    Embed and persist this job's analysis into the repo's own collection:
    README content (motive source), per-file evidence sentences (from the
    graph), and the generated motive/narrative summary text.

    Best-effort by design — a vector-store failure (e.g. no network to
    fetch the embedding model on first use) is logged and swallowed here,
    not raised, so it never fails the summarize job that already
    succeeded and whose result the user is waiting on.
    """
    try:
        collection = _get_or_create_collection(owner, repo)
    except Exception as exc:
        logger.error("Could not open vector collection for %s/%s: %s", owner, repo, exc)
        return

    timestamp = time.time()
    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict] = []

    def _add(chunk_id: str, text: str, chunk_type: str, file_path: str = "") -> None:
        if not text:
            return
        ids.append(chunk_id)
        documents.append(text)
        metadatas.append(
            {
                "owner": owner,
                "repo": repo,
                "job_id": job_id,
                "chunk_type": chunk_type,
                "file_path": file_path,
                "timestamp": timestamp,
            }
        )

    readme_file = next(
        (f for f in files if Path(f["path"]).name.lower().startswith("readme")), None
    )
    if readme_file:
        for i, chunk in enumerate(_chunk_text(redact_secrets(readme_file["content"]))):
            # Chunk ids are stable across re-analyses (no job_id in the id) so
            # upsert replaces the prior version instead of accumulating stale
            # duplicates from every past run.
            _add(f"readme::{readme_file['path']}::{i}", chunk, "readme", readme_file["path"])

    if graph is not None:
        for node_id in graph.nodes():
            sentences = describe_node_neighborhood(graph, node_id)
            for i, sentence in enumerate(sentences):
                _add(f"evidence::{node_id}::{i}", redact_secrets(sentence), "evidence", node_id)

    for field in ("motive", "narrative"):
        text = redact_secrets(result.get(field, ""))
        for i, chunk in enumerate(_chunk_text(text)):
            _add(f"summary::{field}::{i}", chunk, "summary", "")

    if not ids:
        logger.info("Nothing to embed for %s/%s (job %s)", owner, repo, job_id)
        return

    try:
        collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
        logger.info("Stored %d vector chunks for %s/%s (job %s)", len(ids), owner, repo, job_id)
    except Exception as exc:
        logger.error("Failed to store analysis vectors for %s/%s: %s", owner, repo, exc)


def query_repo(owner: str, repo: str, query: str, n_results: int = 5) -> list[dict]:
    """Semantic search scoped to a single repo's own collection — structurally isolated from every other repo."""
    collection = _get_or_create_collection(owner, repo)
    raw = collection.query(query_texts=[query], n_results=n_results)

    ids = raw.get("ids", [[]])[0]
    documents = raw.get("documents", [[]])[0]
    metadatas = raw.get("metadatas", [[]])[0]
    distances = raw.get("distances", [[]])[0]

    return [
        {"id": ids[i], "document": documents[i], "metadata": metadatas[i], "distance": distances[i]}
        for i in range(len(ids))
    ]
