"""
Ingestion: cloning a repo and walking its files.

Deliberately separate from `services/github_service.py`, which only talks
to the GitHub *API* (visibility checks, URL parsing, token verification).
This module does the actual filesystem/heavy work — repo clone, file walk,
structure tree. That split matters: `github_service.py` stays a small,
fast, API-only module usable by any request handler synchronously; this
module is where all the slow, blocking work lives, and it's the piece
that gets pulled into its own Ingestion service (behind the job queue /
message queue) once we split into real microservices. Nothing outside
`app/jobs/` should call these functions directly on the request path —
always go through a job.
"""
import logging
import shutil
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import quote
import httpx
import zipfile
import io

from ..config import settings
from ..services.github_service import parse_repo_url

logger = logging.getLogger(__name__)


def clone_repo(repo_url: str, token: Optional[str] = None, branch: Optional[str] = None) -> str:
    """
    Download a repository zipball and extract it into a temporary directory.
    This replaces GitPython, which requires the 'git' CLI binary to be installed on the OS.
    """
    owner, repo = parse_repo_url(repo_url)
    tmp_dir = tempfile.mkdtemp(prefix=f"repomind_{repo}_")
    
    if branch and branch.strip():
        encoded_branch = quote(branch.strip(), safe="/")
        zip_url = f"https://api.github.com/repos/{owner}/{repo}/zipball/{encoded_branch}"
    else:
        zip_url = f"https://api.github.com/repos/{owner}/{repo}/zipball"
    
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "RepoMind-App",
    }
    if token:
        headers["Authorization"] = f"token {token}"
        
    try:
        with httpx.Client(follow_redirects=True) as client:
            resp = client.get(zip_url, headers=headers, timeout=60.0)
            if resp.status_code != 200 and not token:
                # Fallback to codeload archive URL for public repos if API zipball is rate-limited
                if branch and branch.strip():
                    encoded_branch = quote(branch.strip(), safe="/")
                    fallback_url = f"https://codeload.github.com/{owner}/{repo}/zip/refs/heads/{encoded_branch}"
                else:
                    fallback_url = f"https://codeload.github.com/{owner}/{repo}/zip/HEAD"
                logger.warning(f"GitHub ZIP API returned {resp.status_code}; trying codeload fallback")
                resp = client.get(fallback_url, timeout=60.0)
            if resp.status_code != 200:
                logger.error(f"GitHub ZIP API returned status {resp.status_code}")
                raise RuntimeError("Failed to fetch repository zip archive from GitHub.")
                
        with zipfile.ZipFile(io.BytesIO(resp.content)) as zip_ref:
            zip_ref.extractall(tmp_dir)
            
        extracted_dirs = [p for p in Path(tmp_dir).iterdir() if p.is_dir()]
        if not extracted_dirs:
            raise RuntimeError("Extracted archive has no root directory.")
            
        target_path = str(extracted_dirs[0])
        logger.info(f"Successfully downloaded and extracted {owner}/{repo} into {target_path}")
        return target_path
    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        logger.error(f"Failed to download repository archive for {owner}/{repo}: {e}")
        raise RuntimeError("Failed to download repository content. Check repository access and try again.")


def get_repo_files(repo_path: str) -> list[dict]:
    """
    Walk a cloned repository and return the contents of supported source files.

    Returns:
        List of dicts: { path, content, size }
    """
    repo_root = Path(repo_path)
    files = []

    for file_path in repo_root.rglob("*"):
        if not file_path.is_file():
            continue

        # Check if any parent directory is in the ignore list
        relative = file_path.relative_to(repo_root)
        parts = relative.parts
        if any(part in settings.IGNORED_DIRS for part in parts):
            continue

        # Check if the file is supported
        suffix = file_path.suffix.lower()
        name = file_path.name

        if suffix not in settings.SUPPORTED_EXTENSIONS and name not in settings.SUPPORTED_FILENAMES:
            continue

        # Skip files that are too large
        file_size = file_path.stat().st_size
        if file_size > settings.MAX_FILE_SIZE_BYTES:
            files.append({
                "path": str(relative),
                "content": f"[File too large: {file_size} bytes — skipped]",
                "size": file_size,
            })
            continue

        # Read the file
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
            files.append({
                "path": str(relative),
                "content": content,
                "size": file_size,
            })
        except Exception as e:
            logger.warning(f"Could not read {relative}: {e}")
            files.append({
                "path": str(relative),
                "content": f"[Could not read file: {e}]",
                "size": file_size,
            })

    # Sort by path for consistent output
    files.sort(key=lambda f: f["path"])
    return files


def get_repo_structure(repo_path: str) -> str:
    """Return a text representation of the repository folder tree."""
    repo_root = Path(repo_path)
    lines: list[str] = []

    def add_dir(path: Path, indent: int = 0) -> None:
        entries = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        for entry in entries:
            rel = entry.relative_to(repo_root)
            if any(part in settings.IGNORED_DIRS for part in rel.parts):
                continue

            prefix = "  " * indent
            if entry.is_dir():
                lines.append(f"{prefix}{entry.name}/")
                add_dir(entry, indent + 1)
            else:
                lines.append(f"{prefix}{entry.name}")

    lines.append(f"{repo_root.name}/")
    add_dir(repo_root, 1)
    return "\n".join(lines)


def cleanup_repo(repo_path: str) -> None:
    """Delete a cloned repository's temp directory."""
    try:
        shutil.rmtree(repo_path, ignore_errors=True)
        logger.info(f"Cleaned up {repo_path}")
    except Exception as e:
        logger.warning(f"Failed to clean up {repo_path}: {e}")
