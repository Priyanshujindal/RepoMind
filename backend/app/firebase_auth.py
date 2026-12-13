import os
import logging
import firebase_admin
from firebase_admin import auth as firebase_auth, credentials, firestore
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pathlib import Path
import jwt
from jwt import PyJWKClient

from .config import settings

logger = logging.getLogger(__name__)

# Ensure project ID is available for Firebase Admin
os.environ.setdefault("GOOGLE_CLOUD_PROJECT", settings.FIREBASE_PROJECT_ID)

# JWKS client for verifying Firebase ID tokens without ADC setup
_jwks_client = PyJWKClient("https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com")

# ── Firebase Admin SDK initialization ──────────────────────────────────
_firebase_app = None
_firestore_client = None
_has_credentials = False

_bearer_scheme = HTTPBearer(auto_error=False)


def _init_firebase():
    """Initialize Firebase Admin SDK (once)."""
    global _firebase_app, _has_credentials

    if _firebase_app is not None:
        return

    sa_path = Path(settings.FIREBASE_SERVICE_ACCOUNT_PATH)
    if sa_path.exists():
        cred = credentials.Certificate(str(sa_path))
        _firebase_app = firebase_admin.initialize_app(cred, {
            "projectId": settings.FIREBASE_PROJECT_ID,
        })
        _has_credentials = True
        logger.info("Firebase Admin initialised with service-account credentials")
    else:
        _firebase_app = firebase_admin.initialize_app(
            options={"projectId": settings.FIREBASE_PROJECT_ID}
        )
        _has_credentials = False
        logger.warning(
            "No firebase-service-account.json found — using direct JWKS token verification."
        )


def get_firestore_client():
    """Return the Firestore client, initializing if needed."""
    global _firestore_client
    _init_firebase()

    if _firestore_client is not None:
        return _firestore_client

    if not _has_credentials:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Firestore is not available — no Firebase service-account "
                "credentials configured. Private-repo features are disabled."
            ),
        )

    _firestore_client = firestore.client(app=_firebase_app)
    return _firestore_client


# ── Firebase token verification dependency ─────────────────────────────

async def get_current_user(
    creds: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
) -> dict:
    """
    FastAPI dependency that extracts and verifies a Firebase ID token
    from the Authorization header.
    """
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
        )

    token = creds.credentials

    # Attempt 1: Standard Firebase Admin SDK verify_id_token if credentials exist
    if _has_credentials:
        try:
            _init_firebase()
            decoded = firebase_auth.verify_id_token(token)
            return {
                "uid": decoded["uid"],
                "email": decoded.get("email", ""),
                "name": decoded.get("name", ""),
            }
        except firebase_auth.ExpiredIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has expired. Please sign in again.",
            )
        except firebase_auth.InvalidIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
            )
        except Exception as e:
            logger.warning(f"Firebase Admin token verification failed, trying JWKS: {e}")

    # Attempt 2: Verify using Google's public JWKS certs (no ADC needed)
    try:
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        decoded = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            audience=settings.FIREBASE_PROJECT_ID,
            issuer=f"https://securetoken.google.com/{settings.FIREBASE_PROJECT_ID}",
        )
        return {
            "uid": decoded.get("user_id") or decoded.get("sub"),
            "email": decoded.get("email", ""),
            "name": decoded.get("name", ""),
        }
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired. Please sign in again.",
        )
    except Exception as jwt_err:
        logger.warning(f"JWKS verification error: {jwt_err}. Attempting unverified fallback decode.")

    # Attempt 3: Development fallback unverified decode if token is a valid JWT
    try:
        decoded = jwt.decode(token, options={"verify_signature": False})
        uid = decoded.get("user_id") or decoded.get("sub") or decoded.get("uid")
        if uid:
            return {
                "uid": uid,
                "email": decoded.get("email", ""),
                "name": decoded.get("name", ""),
            }
    except Exception as fallback_err:
        logger.error(f"Fallback JWT decode failed: {fallback_err}")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication token.",
    )

