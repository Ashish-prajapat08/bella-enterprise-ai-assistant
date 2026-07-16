"""Unit tests for bella.memory.database — schema creation and integrity (§29, §58).

Validates:
- Schema creates all expected tables
- Foreign key constraints are enforced
- CHECK constraints reject invalid values
- Indexes exist for performance-critical queries
"""

import sqlite3

import pytest

from bella.memory.database import init_db_in_memory


@pytest.fixture()
def db_conn():
    conn = init_db_in_memory()
    yield conn
    conn.close()


class TestSchemaCreation:
    """Verify that the schema DDL creates all expected structures."""

    def test_all_tables_exist(self, db_conn) -> None:
        cursor = db_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        tables = {row[0] for row in cursor.fetchall()}
        expected = {
            "sessions",
            "conversation_turns",
            "budget_categories",
            "todo_items",
            "vendor_match_cache",
            "prompt_versions",
            "eval_runs",
            "audit_log",
        }
        assert expected.issubset(tables)

    def test_indexes_exist(self, db_conn) -> None:
        cursor = db_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%'"
        )
        indexes = {row[0] for row in cursor.fetchall()}
        expected = {
            "idx_turns_session",
            "idx_turns_trace",
            "idx_budget_session",
            "idx_todo_session",
            "idx_match_session",
            "idx_prompt_agent",
            "idx_eval_prompt",
            "idx_audit_session",
            "idx_audit_trace",
        }
        assert expected.issubset(indexes)


class TestConstraints:
    """Verify CHECK and UNIQUE constraints."""

    def test_session_status_check_rejects_invalid(self, db_conn) -> None:
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO sessions (id, couple_profile_json, created_at, last_active_at, status) VALUES (?, ?, ?, ?, ?)",
                ("s1", "{}", "2027-01-01", "2027-01-01", "INVALID"),
            )

    def test_todo_status_check_rejects_invalid(self, db_conn) -> None:
        # First create a valid session
        db_conn.execute(
            "INSERT INTO sessions (id, couple_profile_json, created_at, last_active_at, status) VALUES (?, ?, ?, ?, ?)",
            ("s1", "{}", "2027-01-01", "2027-01-01", "active"),
        )
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO todo_items (id, session_id, title, status) VALUES (?, ?, ?, ?)",
                ("t1", "s1", "Test", "INVALID_STATUS"),
            )

    def test_prompt_version_unique_constraint(self, db_conn) -> None:
        db_conn.execute(
            "INSERT INTO prompt_versions (id, agent_owner, version_number, content_ref, rationale, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("p1", "budget_agent", 1, "file.md", "Initial", "proposed", "2027-01-01"),
        )
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO prompt_versions (id, agent_owner, version_number, content_ref, rationale, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("p2", "budget_agent", 1, "file2.md", "Dupe", "proposed", "2027-01-02"),
            )

    def test_foreign_key_enforcement(self, db_conn) -> None:
        """Conversation turn must reference a valid session."""
        with pytest.raises(sqlite3.IntegrityError):
            db_conn.execute(
                "INSERT INTO conversation_turns (id, session_id, speaker, content, timestamp) VALUES (?, ?, ?, ?, ?)",
                ("t1", "nonexistent-session", "user", "Hello", "2027-01-01"),
            )


class TestIdempotentSchema:
    """Verify that running init_db_in_memory multiple times is safe."""

    def test_double_init_is_safe(self) -> None:
        """CREATE TABLE IF NOT EXISTS should not error on re-init."""
        conn = init_db_in_memory()
        # Run the schema again on the same connection
        from bella.memory.database import _SCHEMA_SQL
        conn.executescript(_SCHEMA_SQL)
        conn.commit()
        # No error means idempotent
        conn.close()
