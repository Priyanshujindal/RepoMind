from cryptography.fernet import Fernet, InvalidToken
from ..config import settings


from pathlib import Path
import logging

logger = logging.getLogger(__name__)
FALLBACK_KEY_FILE = Path(__file__).resolve().parent.parent.parent / ".fallback_encryption_key"

def _get_fernet() -> Fernet:
    """Create a Fernet instance from the configured encryption key or a generated fallback key."""
    key = settings.ENCRYPTION_KEY
    if not key:
        if FALLBACK_KEY_FILE.exists():
            key = FALLBACK_KEY_FILE.read_text(encoding="utf-8").strip()
        else:
            key = Fernet.generate_key().decode()
            try:
                FALLBACK_KEY_FILE.write_text(key, encoding="utf-8")
                logger.info(f"Generated and saved a fallback encryption key to {FALLBACK_KEY_FILE}")
            except Exception as e:
                logger.error(f"Failed to save fallback encryption key: {e}")
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_token(plaintext: str) -> str:
    """Encrypt a plaintext token and return the ciphertext as a string."""
    f = _get_fernet()
    return f.encrypt(plaintext.encode()).decode()


def decrypt_token(ciphertext: str) -> str:
    """Decrypt a ciphertext token and return the plaintext string."""
    f = _get_fernet()
    try:
        return f.decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        raise ValueError("Failed to decrypt token — key may have changed or data is corrupted.")
