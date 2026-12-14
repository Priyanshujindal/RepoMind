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


async def check_repo_visibility(owner: str, repo: str, token: str | None = None) -> str:
    """
    Check if a GitHub repo is public or private.

    Uses the GitHub API first (with user token if available), and falls back to
    an HTTP HEAD check on github.com/{owner}/{repo} if the unauthenticated API
    is rate-limited (403/429).
    """
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    async with httpx.AsyncClient(follow_redirects=True) as client:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=headers,
        )

        if resp.status_code == 200:
            data = resp.json()
            return "private" if data.get("private") else "public"

        if resp.status_code in (403, 429):
            logger.warning("GitHub API rate limited during visibility check; falling back to web HEAD")
            web_resp = await client.head(f"https://github.com/{owner}/{repo}")
            if web_resp.status_code == 200:
                return "public"
            return "not_found"

    if resp.status_code == 404:
        return "not_found"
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


async def list_repo_branches(owner: str, repo: str, token: str | None = None) -> dict:
    """Fetch default branch and branch list for a GitHub repository."""
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    async with httpx.AsyncClient() as client:
        repo_resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=headers,
            follow_redirects=True,
        )
        if repo_resp.status_code != 200:
            return {"default_branch": None, "branches": []}

        default_branch = repo_resp.json().get("default_branch")
        branches_resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/branches?per_page=100",
            headers=headers,
            follow_redirects=True,
        )

    branches = []
    if branches_resp.status_code == 200:
        branches = [b.get("name") for b in branches_resp.json() if b.get("name")]

    if default_branch and default_branch in branches:
        branches = [default_branch] + [b for b in branches if b != default_branch]

    return {"default_branch": default_branch, "branches": branches}


