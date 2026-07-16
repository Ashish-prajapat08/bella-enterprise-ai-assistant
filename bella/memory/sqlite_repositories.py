"""SQLite repository implementations (§55, ADR-2).

Concrete implementations of the repository interfaces defined in
repositories.py, backed by standard library ``sqlite3``.

Repository interfaces declare ``async def`` for forward-compatibility
with the Postgres swap (§56). SQLite implementations use synchronous
sqlite3 calls internally — acceptable for v1's single-process,
local-disk scope where operations are sub-millisecond.

These are the ONLY modules that know about SQLite — everything above
the Data & Model Layer (§20) depends on the abstract interfaces.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from typing import Optional

from bella.memory.models import (
    AuditLogEntry,
    BudgetCategory,
    ConversationTurn,
    CoupleProfile,
    EvalRun,
    PromptVersion,
    PromptVersionStatus,
    ScoreBreakdown,
    Session,
    SessionStatus,
    Speaker,
    TodoItem,
    TodoStatus,
    VendorMatchCache,
)
from bella.memory.repositories import (
    AuditLogRepository,
    BudgetCategoryRepository,
    ConversationTurnRepository,
    EvalRunRepository,
    PromptVersionRepository,
    SessionRepository,
    TodoItemRepository,
    VendorMatchCacheRepository,
)


# ── Serialization helpers ────────────────────────────────────────────────


def _dt_to_iso(dt: datetime) -> str:
    """Serialize a datetime to ISO-8601 string for SQLite storage."""
    return dt.isoformat()


def _iso_to_dt(s: str) -> datetime:
    """Deserialize an ISO-8601 string from SQLite to datetime."""
    return datetime.fromisoformat(s)


def _date_to_iso(d: Optional[date]) -> Optional[str]:
    """Serialize an optional date to ISO string."""
    return d.isoformat() if d else None


def _iso_to_date(s: Optional[str]) -> Optional[date]:
    """Deserialize an optional ISO string to date."""
    return date.fromisoformat(s) if s else None


# ── SessionRepository ────────────────────────────────────────────────────


class SqliteSessionRepository(SessionRepository):
    """SQLite-backed session persistence."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def create(self, session: Session) -> Session:
        """Persist a new session."""
        self._conn.execute(
            """INSERT INTO sessions (id, couple_profile_json, created_at, last_active_at, status)
               VALUES (?, ?, ?, ?, ?)""",
            (
                session.id,
                session.couple_profile.model_dump_json(),
                _dt_to_iso(session.created_at),
                _dt_to_iso(session.last_active_at),
                session.status.value,
            ),
        )
        self._conn.commit()
        return session

    async def get_by_id(self, session_id: str) -> Optional[Session]:
        """Retrieve a session by ID."""
        cursor = self._conn.execute(
            "SELECT id, couple_profile_json, created_at, last_active_at, status FROM sessions WHERE id = ?",
            (session_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return self._row_to_session(row)

    async def update(self, session: Session) -> Session:
        """Update an existing session."""
        self._conn.execute(
            """UPDATE sessions
               SET couple_profile_json = ?, last_active_at = ?, status = ?
               WHERE id = ?""",
            (
                session.couple_profile.model_dump_json(),
                _dt_to_iso(session.last_active_at),
                session.status.value,
                session.id,
            ),
        )
        self._conn.commit()
        return session

    async def list_by_status(self, status: str) -> list[Session]:
        """List sessions by status."""
        cursor = self._conn.execute(
            "SELECT id, couple_profile_json, created_at, last_active_at, status FROM sessions WHERE status = ? ORDER BY last_active_at DESC",
            (status,),
        )
        rows = cursor.fetchall()
        return [self._row_to_session(row) for row in rows]

    @staticmethod
    def _row_to_session(row: tuple) -> Session:
        """Deserialize a database row to a Session domain model."""
        return Session(
            id=row[0],
            couple_profile=CoupleProfile.model_validate_json(row[1]),
            created_at=_iso_to_dt(row[2]),
            last_active_at=_iso_to_dt(row[3]),
            status=SessionStatus(row[4]),
        )


# ── ConversationTurnRepository ───────────────────────────────────────────


class SqliteConversationTurnRepository(ConversationTurnRepository):
    """SQLite-backed conversation turn persistence. Append-only (§29)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def append(self, turn: ConversationTurn) -> ConversationTurn:
        """Append a conversation turn. No update or delete path exists."""
        self._conn.execute(
            """INSERT INTO conversation_turns
               (id, session_id, speaker, content, timestamp, agents_dispatched_json, trace_id)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                turn.id,
                turn.session_id,
                turn.speaker.value,
                turn.content,
                _dt_to_iso(turn.timestamp),
                json.dumps(turn.agents_dispatched),
                turn.trace_id,
            ),
        )
        self._conn.commit()
        return turn

    async def list_by_session(self, session_id: str) -> list[ConversationTurn]:
        """Retrieve all turns for a session, ordered by timestamp."""
        cursor = self._conn.execute(
            """SELECT id, session_id, speaker, content, timestamp, agents_dispatched_json, trace_id
               FROM conversation_turns WHERE session_id = ? ORDER BY timestamp ASC""",
            (session_id,),
        )
        rows = cursor.fetchall()
        return [self._row_to_turn(row) for row in rows]

    @staticmethod
    def _row_to_turn(row: tuple) -> ConversationTurn:
        """Deserialize a database row to a ConversationTurn domain model."""
        return ConversationTurn(
            id=row[0],
            session_id=row[1],
            speaker=Speaker(row[2]),
            content=row[3],
            timestamp=_iso_to_dt(row[4]),
            agents_dispatched=json.loads(row[5]),
            trace_id=row[6],
        )


# ── BudgetCategoryRepository ────────────────────────────────────────────


class SqliteBudgetCategoryRepository(BudgetCategoryRepository):
    """SQLite-backed budget category persistence."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def upsert(self, category: BudgetCategory) -> BudgetCategory:
        """Create or update a budget category."""
        self._conn.execute(
            """INSERT INTO budget_categories (id, session_id, category_name, allocated_amount, spent_amount, vendor_ref)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   category_name = excluded.category_name,
                   allocated_amount = excluded.allocated_amount,
                   spent_amount = excluded.spent_amount,
                   vendor_ref = excluded.vendor_ref""",
            (
                category.id,
                category.session_id,
                category.category_name,
                category.allocated_amount,
                category.spent_amount,
                category.vendor_ref,
            ),
        )
        self._conn.commit()
        return category

    async def get_by_id(self, category_id: str) -> Optional[BudgetCategory]:
        """Retrieve a budget category by ID."""
        cursor = self._conn.execute(
            "SELECT id, session_id, category_name, allocated_amount, spent_amount, vendor_ref FROM budget_categories WHERE id = ?",
            (category_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return self._row_to_category(row)

    async def list_by_session(self, session_id: str) -> list[BudgetCategory]:
        """Retrieve all budget categories for a session."""
        cursor = self._conn.execute(
            "SELECT id, session_id, category_name, allocated_amount, spent_amount, vendor_ref FROM budget_categories WHERE session_id = ? ORDER BY category_name",
            (session_id,),
        )
        rows = cursor.fetchall()
        return [self._row_to_category(row) for row in rows]

    async def delete(self, category_id: str) -> bool:
        """Delete a budget category."""
        cursor = self._conn.execute(
            "DELETE FROM budget_categories WHERE id = ?", (category_id,)
        )
        self._conn.commit()
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_category(row: tuple) -> BudgetCategory:
        """Deserialize a database row to a BudgetCategory domain model."""
        return BudgetCategory(
            id=row[0],
            session_id=row[1],
            category_name=row[2],
            allocated_amount=row[3],
            spent_amount=row[4],
            vendor_ref=row[5],
        )


# ── TodoItemRepository ──────────────────────────────────────────────────


class SqliteTodoItemRepository(TodoItemRepository):
    """SQLite-backed todo item persistence."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def upsert(self, item: TodoItem) -> TodoItem:
        """Create or update a todo item."""
        self._conn.execute(
            """INSERT INTO todo_items (id, session_id, title, category, due_date, status, depends_on_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   title = excluded.title,
                   category = excluded.category,
                   due_date = excluded.due_date,
                   status = excluded.status,
                   depends_on_json = excluded.depends_on_json""",
            (
                item.id,
                item.session_id,
                item.title,
                item.category,
                _date_to_iso(item.due_date),
                item.status.value,
                json.dumps(item.depends_on),
            ),
        )
        self._conn.commit()
        return item

    async def get_by_id(self, item_id: str) -> Optional[TodoItem]:
        """Retrieve a todo item by ID."""
        cursor = self._conn.execute(
            "SELECT id, session_id, title, category, due_date, status, depends_on_json FROM todo_items WHERE id = ?",
            (item_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return self._row_to_item(row)

    async def list_by_session(self, session_id: str) -> list[TodoItem]:
        """Retrieve all todo items for a session."""
        cursor = self._conn.execute(
            "SELECT id, session_id, title, category, due_date, status, depends_on_json FROM todo_items WHERE session_id = ?",
            (session_id,),
        )
        rows = cursor.fetchall()
        return [self._row_to_item(row) for row in rows]

    async def delete(self, item_id: str) -> bool:
        """Delete a todo item."""
        cursor = self._conn.execute(
            "DELETE FROM todo_items WHERE id = ?", (item_id,)
        )
        self._conn.commit()
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_item(row: tuple) -> TodoItem:
        """Deserialize a database row to a TodoItem domain model."""
        return TodoItem(
            id=row[0],
            session_id=row[1],
            title=row[2],
            category=row[3],
            due_date=_iso_to_date(row[4]),
            status=TodoStatus(row[5]),
            depends_on=json.loads(row[6]),
        )


# ── VendorMatchCacheRepository ──────────────────────────────────────────


class SqliteVendorMatchCacheRepository(VendorMatchCacheRepository):
    """SQLite-backed vendor match cache persistence."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def upsert(self, match: VendorMatchCache) -> VendorMatchCache:
        """Create or update a cached vendor match."""
        self._conn.execute(
            """INSERT INTO vendor_match_cache (id, session_id, vendor_id, match_score, score_breakdown_json, computed_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                   match_score = excluded.match_score,
                   score_breakdown_json = excluded.score_breakdown_json,
                   computed_at = excluded.computed_at""",
            (
                match.id,
                match.session_id,
                match.vendor_id,
                match.match_score,
                match.score_breakdown.model_dump_json(),
                _dt_to_iso(match.computed_at),
            ),
        )
        self._conn.commit()
        return match

    async def list_by_session(self, session_id: str) -> list[VendorMatchCache]:
        """Retrieve all cached matches for a session."""
        cursor = self._conn.execute(
            "SELECT id, session_id, vendor_id, match_score, score_breakdown_json, computed_at FROM vendor_match_cache WHERE session_id = ? ORDER BY match_score DESC",
            (session_id,),
        )
        rows = cursor.fetchall()
        return [self._row_to_match(row) for row in rows]

    async def clear_session(self, session_id: str) -> int:
        """Remove all cached matches for a session."""
        cursor = self._conn.execute(
            "DELETE FROM vendor_match_cache WHERE session_id = ?", (session_id,)
        )
        self._conn.commit()
        return cursor.rowcount

    @staticmethod
    def _row_to_match(row: tuple) -> VendorMatchCache:
        """Deserialize a database row to a VendorMatchCache domain model."""
        return VendorMatchCache(
            id=row[0],
            session_id=row[1],
            vendor_id=row[2],
            match_score=row[3],
            score_breakdown=ScoreBreakdown.model_validate_json(row[4]),
            computed_at=_iso_to_dt(row[5]),
        )


# ── PromptVersionRepository ─────────────────────────────────────────────


class SqlitePromptVersionRepository(PromptVersionRepository):
    """SQLite-backed prompt version persistence."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def create(self, version: PromptVersion) -> PromptVersion:
        """Persist a new prompt version."""
        self._conn.execute(
            """INSERT INTO prompt_versions
               (id, agent_owner, version_number, content_ref, rationale, eval_score, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                version.id,
                version.agent_owner,
                version.version_number,
                version.content_ref,
                version.rationale,
                version.eval_score,
                version.status.value,
                _dt_to_iso(version.created_at),
            ),
        )
        self._conn.commit()
        return version

    async def get_by_id(self, version_id: str) -> Optional[PromptVersion]:
        """Retrieve a prompt version by ID."""
        cursor = self._conn.execute(
            "SELECT id, agent_owner, version_number, content_ref, rationale, eval_score, status, created_at FROM prompt_versions WHERE id = ?",
            (version_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return self._row_to_version(row)

    async def get_active_for_agent(self, agent_owner: str) -> Optional[PromptVersion]:
        """Retrieve the currently active prompt version for an agent."""
        cursor = self._conn.execute(
            "SELECT id, agent_owner, version_number, content_ref, rationale, eval_score, status, created_at FROM prompt_versions WHERE agent_owner = ? AND status = 'active' ORDER BY version_number DESC LIMIT 1",
            (agent_owner,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return self._row_to_version(row)

    async def list_by_agent(self, agent_owner: str) -> list[PromptVersion]:
        """List all prompt versions for an agent, ordered by version_number."""
        cursor = self._conn.execute(
            "SELECT id, agent_owner, version_number, content_ref, rationale, eval_score, status, created_at FROM prompt_versions WHERE agent_owner = ? ORDER BY version_number ASC",
            (agent_owner,),
        )
        rows = cursor.fetchall()
        return [self._row_to_version(row) for row in rows]

    async def update_status(
        self, version_id: str, status: str, eval_score: Optional[float] = None
    ) -> Optional[PromptVersion]:
        """Update a prompt version's status and optionally its eval_score."""
        if eval_score is not None:
            self._conn.execute(
                "UPDATE prompt_versions SET status = ?, eval_score = ? WHERE id = ?",
                (status, eval_score, version_id),
            )
        else:
            self._conn.execute(
                "UPDATE prompt_versions SET status = ? WHERE id = ?",
                (status, version_id),
            )
        self._conn.commit()
        return await self.get_by_id(version_id)

    @staticmethod
    def _row_to_version(row: tuple) -> PromptVersion:
        """Deserialize a database row to a PromptVersion domain model."""
        return PromptVersion(
            id=row[0],
            agent_owner=row[1],
            version_number=row[2],
            content_ref=row[3],
            rationale=row[4],
            eval_score=row[5],
            status=PromptVersionStatus(row[6]),
            created_at=_iso_to_dt(row[7]),
        )


# ── EvalRunRepository ───────────────────────────────────────────────────


class SqliteEvalRunRepository(EvalRunRepository):
    """SQLite-backed eval run persistence."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def create(self, run: EvalRun) -> EvalRun:
        """Persist a new evaluation run."""
        self._conn.execute(
            """INSERT INTO eval_runs
               (id, prompt_version_id, golden_set_version, score_breakdown_json, passed_gate, run_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                run.id,
                run.prompt_version_id,
                run.golden_set_version,
                json.dumps(run.score_breakdown),
                1 if run.passed_gate else 0,
                _dt_to_iso(run.run_at),
            ),
        )
        self._conn.commit()
        return run

    async def list_by_prompt_version(self, prompt_version_id: str) -> list[EvalRun]:
        """List eval runs for a prompt version."""
        cursor = self._conn.execute(
            "SELECT id, prompt_version_id, golden_set_version, score_breakdown_json, passed_gate, run_at FROM eval_runs WHERE prompt_version_id = ? ORDER BY run_at DESC",
            (prompt_version_id,),
        )
        rows = cursor.fetchall()
        return [self._row_to_run(row) for row in rows]

    async def list_all(self, limit: int = 50) -> list[EvalRun]:
        """List recent eval runs."""
        cursor = self._conn.execute(
            "SELECT id, prompt_version_id, golden_set_version, score_breakdown_json, passed_gate, run_at FROM eval_runs ORDER BY run_at DESC LIMIT ?",
            (limit,),
        )
        rows = cursor.fetchall()
        return [self._row_to_run(row) for row in rows]

    @staticmethod
    def _row_to_run(row: tuple) -> EvalRun:
        """Deserialize a database row to an EvalRun domain model."""
        return EvalRun(
            id=row[0],
            prompt_version_id=row[1],
            golden_set_version=row[2],
            score_breakdown=json.loads(row[3]),
            passed_gate=bool(row[4]),
            run_at=_iso_to_dt(row[5]),
        )


# ── AuditLogRepository ──────────────────────────────────────────────────


class SqliteAuditLogRepository(AuditLogRepository):
    """SQLite-backed audit log persistence. Append-only (§29)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    async def append(self, entry: AuditLogEntry) -> AuditLogEntry:
        """Append an audit log entry. No update or delete path exists."""
        self._conn.execute(
            """INSERT INTO audit_log
               (id, session_id, event_type, payload_json, trace_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                entry.id,
                entry.session_id,
                entry.event_type,
                json.dumps(entry.payload),
                entry.trace_id,
                _dt_to_iso(entry.created_at),
            ),
        )
        self._conn.commit()
        return entry

    async def list_by_session(self, session_id: str) -> list[AuditLogEntry]:
        """Retrieve audit entries for a session."""
        cursor = self._conn.execute(
            "SELECT id, session_id, event_type, payload_json, trace_id, created_at FROM audit_log WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        )
        rows = cursor.fetchall()
        return [self._row_to_entry(row) for row in rows]

    async def list_by_trace_id(self, trace_id: str) -> list[AuditLogEntry]:
        """Retrieve audit entries by trace_id."""
        cursor = self._conn.execute(
            "SELECT id, session_id, event_type, payload_json, trace_id, created_at FROM audit_log WHERE trace_id = ? ORDER BY created_at ASC",
            (trace_id,),
        )
        rows = cursor.fetchall()
        return [self._row_to_entry(row) for row in rows]

    @staticmethod
    def _row_to_entry(row: tuple) -> AuditLogEntry:
        """Deserialize a database row to an AuditLogEntry domain model."""
        return AuditLogEntry(
            id=row[0],
            session_id=row[1],
            event_type=row[2],
            payload=json.loads(row[3]),
            trace_id=row[4],
            created_at=_iso_to_dt(row[5]),
        )
