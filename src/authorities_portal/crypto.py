"""Fernet-based helpers for symmetric encryption and session tokens.

Key derivation: SHA-256(secret_key) → 32 bytes → URL-safe base64 → Fernet key.
Any non-empty string is therefore a valid SECRET_KEY.

Encrypted storage format:  "enc:" + base64url(Fernet-ciphertext)
Legacy plaintext values (written before encryption was enabled) are returned
as-is so existing deployments survive the upgrade without a forced migration.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time

from cryptography.fernet import Fernet, InvalidToken

_ENC_PREFIX = "enc:"
_SESSION_TTL = 8 * 3600  # 8 hours


def _fernet(secret_key: str) -> Fernet:
    raw = hashlib.sha256(secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


def encrypt_value(secret_key: str, plaintext: str) -> str:
    return _ENC_PREFIX + _fernet(secret_key).encrypt(plaintext.encode()).decode()


def decrypt_value(secret_key: str, stored: str) -> str:
    """Decrypt a stored value.  Returns plaintext unchanged for legacy unencrypted rows."""
    if not stored.startswith(_ENC_PREFIX):
        return stored
    try:
        return _fernet(secret_key).decrypt(stored[len(_ENC_PREFIX):].encode()).decode()
    except InvalidToken:
        return stored


def make_session_token(secret_key: str, username: str, ttl: int = _SESSION_TTL) -> str:
    payload = json.dumps({"u": username, "exp": time.time() + ttl})
    return _fernet(secret_key).encrypt(payload.encode()).decode()


def verify_session_token(secret_key: str, token: str) -> str | None:
    """Return the username if the token is valid and unexpired, else None."""
    try:
        payload = json.loads(_fernet(secret_key).decrypt(token.encode()).decode())
        if payload.get("exp", 0) > time.time():
            return payload.get("u")
    except Exception:
        pass
    return None
