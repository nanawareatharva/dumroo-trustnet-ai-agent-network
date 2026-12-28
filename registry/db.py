"""SQLite persistence layer for the Registry."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DEFAULT_DB_PATH = Path("data/registry.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS agents (
    agent_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    public_key TEXT UNIQUE NOT NULL,
    owner TEXT NOT NULL,
    skills_json TEXT NOT NULL,
    permissions_json TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    card_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'probation',
    suspect_ring INTEGER NOT NULL DEFAULT 0,
    registered_at TEXT NOT NULL,
    tasks_completed INTEGER NOT NULL DEFAULT 0,
    trust_score REAL NOT NULL DEFAULT 0.5
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    requester_id TEXT NOT NULL,
    worker_id TEXT NOT NULL,
    skill_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ratings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT UNIQUE NOT NULL,
    rater_id TEXT NOT NULL,
    ratee_id TEXT NOT NULL,
    outcome TEXT NOT NULL,
    rater_trust REAL NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS seen_nonces (
    nonce TEXT PRIMARY KEY,
    seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS network_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS provenance_certificates (
    task_id TEXT PRIMARY KEY,
    summary TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    signature TEXT NOT NULL
);
"""


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Initialize SQLite schema and default network state."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.execute(
            "INSERT OR IGNORE INTO network_state (key, value) VALUES ('paused', 'false')"
        )
        conn.commit()


@contextmanager
def get_conn(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with Row factory enabled."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
