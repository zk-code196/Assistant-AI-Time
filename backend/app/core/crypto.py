"""Symmetric encryption for user-provided task secrets.

The key is derived from MASTER_KEY. Secrets are encrypted at rest and never
returned by the API (only their names are exposed).
"""
import base64
import hashlib
import json
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    raw = (settings.master_key or "").strip().encode("utf-8")
    # Accept both standard and URL-safe base64 keys ("+/" vs "-_").
    candidate = raw.translate(bytes.maketrans(b"+/", b"-_"))
    try:
        return Fernet(candidate)
    except Exception:
        digest = hashlib.sha256(raw).digest()
        return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_json(data: dict) -> str:
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return _fernet().encrypt(payload).decode("utf-8")


def decrypt_json(token: str) -> dict:
    if not token:
        return {}
    try:
        raw = _fernet().decrypt(token.encode("utf-8"))
        value = json.loads(raw.decode("utf-8"))
        return value if isinstance(value, dict) else {}
    except (InvalidToken, ValueError, TypeError):
        return {}
