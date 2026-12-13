import logging
import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from pydantic import BaseModel
from ..config import settings
from ..firebase_auth import get_current_user
from ..services.token_storage import save_user_github_token, get_user_github_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth/github", tags=["GitHub OAuth"])

# In-memory state store for CSRF protection during OAuth
_oauth_states: dict[str, str] = {}


class PATRequest(BaseModel):
    token: str


@router.get("/connect")
async def github_connect(user: dict = Depends(get_current_user)):
    if not settings.GITHUB_CLIENT_ID:
        raise HTTPException(
            status_code=400,
            detail="GitHub OAuth Client ID is not configured. You can connect using a GitHub Personal Access Token (PAT) instead."
        )

    state = secrets.token_urlsafe(32)
    _oauth_states[state] = user["uid"]

    params = {
        "client_id": settings.GITHUB_CLIENT_ID,
        "redirect_uri": settings.GITHUB_REDIRECT_URI,
        "scope": settings.GITHUB_OAUTH_SCOPES,
        "state": state,
        "prompt": "select_account",
    }
    github_url = f"https://github.com/login/oauth/authorize?{urlencode(params)}"

    return {"redirect_url": github_url}


@router.get("/callback")
async def github_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
):
    if error:
        safe_msg = error_description or error
        return HTMLResponse(
            content=f"""
<!DOCTYPE html>
<html>
<head><title>GitHub Connection Failed</title></head>
<body style="background:#0a0e17;color:#f0f2f5;font-family:Inter,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;">
    <div style="text-align:center;max-width:520px;padding:24px;">
        <p style="font-size:1.25rem;">GitHub connection was cancelled or failed.</p>
        <p style="color:#8b95a8;">{safe_msg}</p>
    </div>
    <script>
        if (window.opener) {{
            window.opener.postMessage({{ type: 'GITHUB_CONNECT_FAILED' }}, '*');
        }}
        setTimeout(() => window.close(), 1800);
    </script>
</body>
</html>
""",
            status_code=400,
        )

    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing OAuth code or state.")

    uid = _oauth_states.pop(state, None)
    if not uid:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state.")

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://github.com/login/oauth/access_token",
            json={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.GITHUB_REDIRECT_URI,
            },
            headers={"Accept": "application/json"},
        )

    if resp.status_code != 200:
        logger.error(f"GitHub token exchange failed: {resp.status_code} {resp.text}")
        raise HTTPException(status_code=502, detail="Failed to exchange code with GitHub.")

    data = resp.json()
    access_token = data.get("access_token")

    if not access_token:
        error = data.get("error_description", data.get("error", "Unknown error"))
        logger.error(f"GitHub OAuth error: {error}")
        raise HTTPException(status_code=400, detail=f"GitHub OAuth failed: {error}")

    # Get GitHub username
    github_username = ""
    async with httpx.AsyncClient() as client:
        user_resp = await client.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"token {access_token}",
                "Accept": "application/vnd.github.v3+json",
            },
        )
        if user_resp.status_code == 200:
            github_username = user_resp.json().get("login", "")

    save_user_github_token(uid, access_token, github_username)
    logger.info(f"Stored GitHub token for user {uid} (GitHub: {github_username})")

    return HTMLResponse(
        content="""
<!DOCTYPE html>
<html>
<head><title>GitHub Connected</title></head>
<body style="background:#0a0e17;color:#f0f2f5;font-family:Inter,sans-serif;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;">
    <div style="text-align:center;">
        <p style="font-size:1.5rem;">✅ GitHub Connected!</p>
        <p style="color:#8b95a8;">This window will close automatically...</p>
    </div>
    <script>
        if (window.opener) {
            window.opener.postMessage({ type: 'GITHUB_CONNECTED' }, '*');
        }
        setTimeout(() => window.close(), 1500);
    </script>
</body>
</html>
""",
        status_code=200,
    )


@router.post("/save_pat")
async def save_github_pat(
    body: PATRequest,
    user: dict = Depends(get_current_user),
):
    """
    Validate and save a GitHub Personal Access Token (PAT) for private repo access.
    """
    token = body.token.strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token cannot be empty.")

    # Validate token against GitHub API
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://api.github.com/user",
            headers={
                "Authorization": f"token {token}",
                "Accept": "application/vnd.github.v3+json",
            },
        )

    if resp.status_code == 401:
        raise HTTPException(status_code=400, detail="Invalid GitHub token. Please check your token and try again.")
    elif resp.status_code != 200:
        raise HTTPException(status_code=400, detail=f"GitHub API returned error {resp.status_code}. Unable to verify token.")

    github_username = resp.json().get("login", "")
    save_user_github_token(user["uid"], token, github_username)
    
    return {
        "connected": True,
        "github_username": github_username,
        "message": f"Successfully connected GitHub account (@{github_username})!"
    }


@router.get("/status")
async def github_status(user: dict = Depends(get_current_user)):
    """
    Check whether the current user has connected their GitHub account.
    """
    _, username, connected = get_user_github_token(user["uid"])
    return {
        "connected": connected,
        "github_username": username,
    }


@router.post("/disconnect")
async def github_disconnect(user: dict = Depends(get_current_user)):
    """
    Remove the stored GitHub token for the current user.
    """
    save_user_github_token(user["uid"], None, "")
    return {"disconnected": True}

