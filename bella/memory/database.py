"""SQLite database initialization and connection management (§55, ADR-2).

Provides schema creation and connection lifecycle for the SQLite persistence
layer. All table definitions match §29 (Database Design) exactly.

Uses standard library ``sqlite3`` — no external dependency required.
The repository abstraction (§33) ensures that swapping to Postgres (§56)
touches only this module and sqlite_repositories.py — never agent code.
"""

from __future__ import annotations

import sqlite3


# ── Schema DDL (§29) ───────────────────────────────────────────────────

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    couple_profile_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'idle', 'closed', 'reflected'))
);

CREATE TABLE IF NOT EXISTS conversation_turns (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    speaker TEXT NOT NULL CHECK (speaker IN ('user', 'system')),
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    agents_dispatched_json TEXT NOT NULL DEFAULT '[]',
    trace_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_turns_session ON conversation_turns(session_id);
CREATE INDEX IF NOT EXISTS idx_turns_trace ON conversation_turns(trace_id);

CREATE TABLE IF NOT EXISTS budget_categories (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    category_name TEXT NOT NULL,
    allocated_amount REAL NOT NULL DEFAULT 0.0,
    spent_amount REAL NOT NULL DEFAULT 0.0,
    vendor_ref TEXT
);
CREATE INDEX IF NOT EXISTS idx_budget_session ON budget_categories(session_id);

CREATE TABLE IF NOT EXISTS todo_items (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    title TEXT NOT NULL,
    category TEXT,
    due_date TEXT,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'in_progress', 'completed', 'skipped')),
    depends_on_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_todo_session ON todo_items(session_id);

CREATE TABLE IF NOT EXISTS vendor_match_cache (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id),
    vendor_id TEXT NOT NULL,
    match_score REAL NOT NULL,
    score_breakdown_json TEXT NOT NULL,
    computed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_match_session ON vendor_match_cache(session_id);

CREATE TABLE IF NOT EXISTS prompt_versions (
    id TEXT PRIMARY KEY,
    agent_owner TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    content_ref TEXT NOT NULL,
    rationale TEXT NOT NULL,
    eval_score REAL,
    status TEXT NOT NULL DEFAULT 'proposed'
        CHECK (status IN ('proposed', 'evaluated', 'active', 'discarded')),
    created_at TEXT NOT NULL,
    UNIQUE(agent_owner, version_number)
);
CREATE INDEX IF NOT EXISTS idx_prompt_agent ON prompt_versions(agent_owner);

CREATE TABLE IF NOT EXISTS eval_runs (
    id TEXT PRIMARY KEY,
    prompt_version_id TEXT REFERENCES prompt_versions(id),
    golden_set_version TEXT NOT NULL,
    score_breakdown_json TEXT NOT NULL DEFAULT '{}',
    passed_gate INTEGER NOT NULL DEFAULT 0,
    run_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_eval_prompt ON eval_runs(prompt_version_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    session_id TEXT REFERENCES sessions(id),
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    trace_id TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_session ON audit_log(session_id);
CREATE INDEX IF NOT EXISTS idx_audit_trace ON audit_log(trace_id);
"""


def init_db(db_path: str) -> sqlite3.Connection:
    """Open (or create) the SQLite database and ensure the schema exists.

    Foreign keys are enabled for referential integrity (§29).
    WAL journal mode is used for better concurrent read performance.
    """
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(_SCHEMA_SQL)
    conn.commit()
    return conn


def init_db_in_memory() -> sqlite3.Connection:
    """Create an in-memory SQLite database for testing (§58).

    Returns a connection with the full schema applied, suitable for
    unit tests that need real SQL behavior without disk I/O.
    """
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(_SCHEMA_SQL)
    conn.commit()
    return conn


def close_db(conn: sqlite3.Connection) -> None:
    """Gracefully close the database connection."""
    conn.close()
