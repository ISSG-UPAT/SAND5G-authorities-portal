"""Runtime settings overrides stored in SQLite, vendored from
sand5g_portal.settings_store.

Env vars are loaded once at startup by pydantic-settings (frozen, lru_cached).
This store lets operators update a subset of settings from the UI without
restarting the process. DB values take precedence over env vars.

Values are NEVER returned to the UI — only whether a key is set or not.

Trimmed to just the SettingsStore class itself — the upstream module also
defines the operator portal's own EDITABLE_SETTINGS list, which this tool
never uses (it always passes its own `editable=AUTHORITY_EDITABLE_SETTINGS`,
see editable_settings.py), so `editable` is required here rather than
falling back to an operator-specific default.
"""

from __future__ import annotations

from .crypto import decrypt_value, encrypt_value
from .db import Database, utciso


class SettingsStore:
    """Thin wrapper around the portal_settings DB table.

    When a secret key is provided, sensitive fields (sensitive=True in the
    `editable` list passed in) are Fernet-encrypted before being written to
    SQLite. Legacy plaintext rows are decrypted transparently on read.
    """

    def __init__(self, db: Database, secret_key: str | None = None, editable: list[dict] | None = None):
        self._db = db
        self._secret_key = secret_key
        self._editable = editable if editable is not None else []
        self._key_meta = {s["key"]: s for s in self._editable}
        self._cache: dict[str, str] = {}  # always stores the encrypted form
        self._load()

    def _load(self) -> None:
        with self._db.connect() as conn:
            rows = conn.execute("SELECT key, value FROM portal_settings").fetchall()
        self._cache = {r["key"]: r["value"] for r in rows}

    def _is_sensitive(self, key: str) -> bool:
        return self._key_meta.get(key, {}).get("sensitive", False)

    def _encrypt(self, key: str, value: str) -> str:
        if self._secret_key and self._is_sensitive(key):
            return encrypt_value(self._secret_key, value)
        return value

    def _decrypt(self, key: str, stored: str) -> str:
        if self._secret_key and self._is_sensitive(key):
            return decrypt_value(self._secret_key, stored)
        return stored

    def get(self, key: str) -> str | None:
        raw = self._cache.get(key)
        if raw is None:
            return None
        return self._decrypt(key, raw)

    def set(self, key: str, value: str) -> None:
        if key not in self._key_meta:
            raise ValueError(f"Unknown settings key: {key!r}")
        to_store = self._encrypt(key, value)
        with self._db.connect() as conn:
            conn.execute(
                """
                INSERT INTO portal_settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, to_store, utciso()),
            )
        self._cache[key] = to_store

    def delete(self, key: str) -> None:
        with self._db.connect() as conn:
            conn.execute("DELETE FROM portal_settings WHERE key = ?", (key,))
        self._cache.pop(key, None)

    def is_set_in_db(self, key: str) -> bool:
        return key in self._cache

    def effective(self, key: str, settings_obj) -> str | None:
        """Return DB override (decrypted) if present, else fall back to the env-loaded Settings value."""
        if key in self._cache:
            return self._decrypt(key, self._cache[key])
        return getattr(settings_obj, key, None)

    def status_for_ui(self, settings_obj) -> list[dict]:
        """Return metadata + 'is_set' flag for every editable key. Never includes the value."""
        result = []
        for meta in self._editable:
            key = meta["key"]
            env_val = getattr(settings_obj, key, None)
            db_val = self._cache.get(key)
            is_set = bool(db_val or env_val)
            source = "db" if db_val else ("env" if env_val else "default")
            result.append(
                {
                    **meta,
                    "is_set": is_set,
                    "source": source,
                }
            )
        return result
