"""SQLite storage for audit history (Python's built-in sqlite3, no ORM needed).

One row per audit. The complete result is stored as JSON, plus a few columns that
the history list needs (url, domain, score, status, dates).
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from typing import Optional

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS audits (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    domain TEXT NOT NULL,
    status TEXT NOT NULL,            -- running | completed | failed
    score REAL,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    error TEXT,
    result_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_audits_domain ON audits(domain, created_at);
"""


@contextmanager
def connect(path: Optional[str] = None):
    path = path or settings.database_path
    if path != ":memory:":
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def insert_running(audit_id: str, url: str, domain: str, created_at: str) -> None:
    with connect() as c:
        c.execute("INSERT INTO audits (id, url, domain, status, created_at) VALUES (?, ?, ?, 'running', ?)",
                  (audit_id, url, domain, created_at))


def save_result(audit_id: str, result: dict) -> None:
    with connect() as c:
        c.execute("UPDATE audits SET status='completed', score=?, finished_at=?, result_json=? WHERE id=?",
                  (result["score"]["overall"], result["finished_at"], json.dumps(result), audit_id))


def save_failure(audit_id: str, error: str, finished_at: str) -> None:
    with connect() as c:
        c.execute("UPDATE audits SET status='failed', error=?, finished_at=? WHERE id=?", (error, finished_at, audit_id))


def get(audit_id: str) -> Optional[dict]:
    with connect() as c:
        row = c.execute("SELECT * FROM audits WHERE id=?", (audit_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["result"] = json.loads(d.pop("result_json")) if d.get("result_json") else None
    return d


def list_audits(limit: int = 50) -> list[dict]:
    with connect() as c:
        rows = c.execute("SELECT id, url, domain, status, score, created_at, finished_at, error FROM audits "
                         "ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def mark_interrupted() -> None:
    """Audits that were running when the server stopped can never finish."""
    with connect() as c:
        c.execute("UPDATE audits SET status='failed', error='Server restarted during audit' WHERE status='running'")
