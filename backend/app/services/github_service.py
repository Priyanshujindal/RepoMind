"""
GitHub API interactions only — visibility checks, URL parsing, token-based
access verification. Fast, non-blocking, safe to call directly from a
request handler.

Repo cloning and file walking live in `app/ingestion/service.py` instead —
that's the slow/heavy path that goes through the job queue, not here.
"""
import os
import re
import logging

import httpx

from ..config import settings

logger = logging.getLogger(__name__)



def parse_repo_url(url: str) -> tuple[str, str]:
    """
    Extract owner and repo name from a GitHub URL.

    Supports:
        https://github.com/owner/repo
        https://github.com/owner/repo.git
        https://github.com/owner/repo/tree/main/...
    """
    # Strip trailing slashes and .git
    url = url.strip().rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]

    pattern = r"github\.com/([^/]+)/([^/]+)"
    match = re.search(pattern, url)
    if not match:
        raise ValueError(f"Invalid GitHub URL: {url}")

    return match.group(1), match.group(2)


async def check_repo_visibility(owner: str, repo: str) -> str:
    """
    Check if a GitHub repo is public or private.

    Returns:
        "public", "private", or "not_found"
    """
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers={"Accept": "application/vnd.github.v3+json"},
            follow_redirects=True,
        )

    if resp.status_code == 200:
        data = resp.json()
        return "private" if data.get("private") else "public"
    elif resp.status_code == 404:
        # Could be private (invisible to unauthenticated) or truly not found
        return "not_found"
    elif resp.status_code == 403:
        # Rate limited
        logger.warning("GitHub API rate limited during visibility check")
        return "not_found"
    else:
        logger.error(f"GitHub API returned {resp.status_code} for {owner}/{repo}")
        return "not_found"


async def check_repo_with_token(owner: str, repo: str, token: str) -> str:
    """
    Check repo visibility/access using an authenticated request.

    Returns:
        "accessible", "forbidden", "unauthorized", or "not_found"
    """
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers={
                "Accept": "application/vnd.github.v3+json",
                "Authorization": f"token {token}",
            },
            follow_redirects=True,
        )

    if resp.status_code == 200:
        return "accessible"
    elif resp.status_code == 401:
        return "unauthorized"
    elif resp.status_code == 404:
        return "not_found"
    elif resp.status_code == 403:
        return "forbidden"
    else:
        return "not_found"


