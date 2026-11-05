"""Minimal SQLite wrapper, vendored from sand5g_portal.db.

Trimmed to just what authorities-portal actually uses: SettingsStore's
`portal_settings` key/value table. The upstream sand5g_portal.db.Database
has many more tables (tools, jobs, spa_runs, ...) that this tool never
touches.
"""
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator


def utcnow() -> datetime:
    return datetime.now(UTC)


def utciso() -> str:
    return utcnow().isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS portal_settings (
                    key        TEXT PRIMARY KEY,
                    value      TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
