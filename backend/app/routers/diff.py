import json
import logging
import re

import google.generativeai as genai
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..config import settings
from ..firebase_auth import get_current_user
from ..security.secret_scanner import find_secrets, redact_secrets
from ..services.token_storage import get_user_github_token

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Diff"])

_PR_PATTERN = re.compile(r"github\.com/([^/]+)/([^/]+)/pull/(\d+)", re.IGNORECASE)
_COMMIT_PATTERN = re.compile(r"github\.com/([^/]+)/([^/]+)/commit/([0-9a-fA-F]{7,40})", re.IGNORECASE)


class DiffRequest(BaseModel):
    url: str


def _parse_diff_url(url: str) -> tuple[str, str, str, str]:
    """Return (kind, owner, repo, ref) where kind is 'pr' or 'commit'."""
    cleaned = url.strip()
    pr_match = _PR_PATTERN.search(cleaned)
    if pr_match:
        return "pr", pr_match.group(1), pr_match.group(2), pr_match.group(3)
    commit_match = _COMMIT_PATTERN.search(cleaned)
    if commit_match:
        return "commit", commit_match.group(1), commit_match.group(2), commit_match.group(3)
    raise ValueError("URL must be a GitHub Pull Request (/pull/123) or Commit (/commit/<sha>) URL.")


def _extract_gemini_text(response) -> str:
    """Safely extract text from single- or multi-part Gemini responses."""
    parts_text: list[str] = []
    candidates = getattr(response, "candidates", None) or []
    if candidates:
        content = getattr(candidates[0], "content", None)
        for part in (getattr(content, "parts", None) or []):
            if getattr(part, "thought", False):
                continue
            txt = getattr(part, "text", None)
            if txt:
                parts_text.append(txt)
    if parts_text:
        return "\n".join(parts_text).strip()
    try:
        return (response.text or "").strip()
    except Exception:
        return ""


async def _summarize_diff_with_llm(kind: str, owner: str, repo: str, title: str, files: list[dict]) -> dict:
    if not settings.GEMINI_API_KEY:
        return {
            "summary": "GEMINI_API_KEY is not configured. Showing raw diff statistics and changed files.",
            "risks": [],
        }

    patch_blocks = []
    budget = 28000
    used = 0
    for f in files[:25]:
        patch = f.get("patch") or "(binary or too large to display)"
        block = f"\n--- {f['filename']} ({f['status']}, +{f['additions']}/-{f['deletions']}) ---\n{patch[:3000]}\n"
        if used + len(block) > budget:
            break
        patch_blocks.append(block)
        used += len(block)

    prompt = f"""You are reviewing a GitHub {kind.upper()} for {owner}/{repo}.
Title: {title}

Changed files & patches:
{''.join(patch_blocks)}

Respond with ONLY a valid JSON object (no markdown fences) with these exact keys:
{{
  "summary": "2-4 sentences summarizing what this {kind} changes and why.",
  "risks": ["list of 0-5 specific review notes, breaking changes, or security/bug risks observed in the diff"]
}}"""

    try:
        genai.configure(api_key=settings.GEMINI_API_KEY)
        model = genai.GenerativeModel(settings.GEMINI_MODEL)
        resp = await model.generate_content_async(
            prompt,
            generation_config={"max_output_tokens": 2048, "temperature": 0.2},
        )
        text = _extract_gemini_text(resp)
        if text.startswith("```"):
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
            text = text.strip()
        data = json.loads(text)
        return {
            "summary": data.get("summary", ""),
            "risks": data.get("risks", [])[:5],
        }
    except Exception as e:
        logger.warning("Diff LLM summary failed: %s", e)
        return {
            "summary": f"Modified {len(files)} file(s). AI diff summary unavailable ({e}).",
            "risks": [],
        }


@router.post("/analyze-diff")
async def analyze_diff(body: DiffRequest, user: dict = Depends(get_current_user)):
    """Analyze a GitHub Pull Request or Commit diff for summary, risks, and secret leaks."""
    try:
        kind, owner, repo, ref = _parse_diff_url(body.url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    token, _, connected = get_user_github_token(user["uid"])
    headers = {"Accept": "application/vnd.github.v3+json"}
    if connected and token:
        headers["Authorization"] = f"token {token}"

    async with httpx.AsyncClient(follow_redirects=True, timeout=30.0) as client:
        if kind == "pr":
            meta_resp = await client.get(f"https://api.github.com/repos/{owner}/{repo}/pulls/{ref}", headers=headers)
            if meta_resp.status_code != 200:
                raise HTTPException(status_code=meta_resp.status_code, detail="Could not fetch Pull Request from GitHub.")
            meta = meta_resp.json()
            files_resp = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/pulls/{ref}/files?per_page=100",
                headers=headers,
            )
            raw_files = files_resp.json() if files_resp.status_code == 200 else []
            title = meta.get("title", f"PR #{ref}")
            author = (meta.get("user") or {}).get("login", "unknown")
            state = meta.get("state", "open")
            html_url = meta.get("html_url", body.url)
        else:
            meta_resp = await client.get(f"https://api.github.com/repos/{owner}/{repo}/commits/{ref}", headers=headers)
            if meta_resp.status_code != 200:
                raise HTTPException(status_code=meta_resp.status_code, detail="Could not fetch Commit from GitHub.")
            meta = meta_resp.json()
            raw_files = meta.get("files") or []
            title = ((meta.get("commit") or {}).get("message") or f"Commit {ref[:7]}").splitlines()[0]
            author = (meta.get("author") or {}).get("login") or ((meta.get("commit") or {}).get("author") or {}).get("name", "unknown")
            state = "committed"
            html_url = meta.get("html_url", body.url)

    files_out = []
    total_add = 0
    total_del = 0
    pseudo_files_for_scan = []

    for f in raw_files:
        patch = f.get("patch") or ""
        redacted_patch = redact_secrets(patch) if patch else ""
        adds = int(f.get("additions") or 0)
        dels = int(f.get("deletions") or 0)
        total_add += adds
        total_del += dels
        filename = f.get("filename", "")
        files_out.append({
            "filename": filename,
            "status": f.get("status", "modified"),
            "additions": adds,
            "deletions": dels,
            "patch": redacted_patch[:6000],
        })
        if patch:
            pseudo_files_for_scan.append({"path": filename, "content": patch})

    secret_alerts = []
    for pf in pseudo_files_for_scan:
        secret_alerts.extend(find_secrets(pf["path"], pf["content"]))
    ai_review = await _summarize_diff_with_llm(kind, owner, repo, title, files_out)

    return {
        "kind": kind,
        "owner": owner,
        "repo": repo,
        "ref": ref,
        "title": title,
        "author": author,
        "state": state,
        "url": html_url,
        "stats": {
            "files_changed": len(files_out),
            "additions": total_add,
            "deletions": total_del,
        },
        "summary": ai_review["summary"],
        "risks": ai_review["risks"],
        "secret_alerts": secret_alerts,
        "files": files_out,
    }
