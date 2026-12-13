import json
import logging
from pathlib import Path
from ..firebase_auth import get_firestore_client
from .crypto_service import encrypt_token, decrypt_token

logger = logging.getLogger(__name__)

LOCAL_TOKENS_FILE = Path(__file__).resolve().parent.parent.parent / "user_tokens.json"


def _load_local_tokens() -> dict:
    if LOCAL_TOKENS_FILE.exists():
        try:
            return json.loads(LOCAL_TOKENS_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            logger.error(f"Error reading local tokens file: {e}")
            return {}
    return {}


def _save_local_tokens(data: dict):
    try:
        LOCAL_TOKENS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception as e:
        logger.error(f"Error saving local tokens file: {e}")


def save_user_github_token(uid: str, token: str | None, username: str = "") -> bool:
    """Save user's GitHub access token / PAT."""
    encrypted = encrypt_token(token) if token else None

    # Try Firestore first if configured
    try:
        db = get_firestore_client()
        db.collection("users").document(uid).set(
            {
                "github_token": encrypted,
                "github_username": username,
                "github_connected": bool(token),
            },
            merge=True,
        )
        return True
    except Exception:
        logger.info("Firestore unconfigured/unavailable. Using local file token storage.")

    # Fallback to local token storage
    tokens = _load_local_tokens()
    tokens[uid] = {
        "github_token": encrypted,
        "github_username": username,
        "github_connected": bool(token),
    }
    _save_local_tokens(tokens)
    return True


def get_user_github_token(uid: str) -> tuple[str | None, str, bool]:
    """Retrieve user's GitHub access token, username, and connection status."""
    # Try Firestore first
    try:
        db = get_firestore_client()
        doc = db.collection("users").document(uid).get()
        if doc.exists:
            data = doc.to_dict()
            encrypted = data.get("github_token")
            token = decrypt_token(encrypted) if encrypted else None
            return token, data.get("github_username", ""), data.get("github_connected", False)
    except Exception:
        pass

    # Fallback to local token storage
    tokens = _load_local_tokens()
    user_data = tokens.get(uid, {})
    encrypted = user_data.get("github_token")
    token = None
    if encrypted:
        try:
            token = decrypt_token(encrypted)
        except Exception:
            token = encrypted

    return token, user_data.get("github_username", ""), user_data.get("github_connected", False)
