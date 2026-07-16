"""Unit tests for SQLite repository implementations (§29, §55, §58).

Uses in-memory SQLite databases for full isolation. Tests verify:
- CRUD operations round-trip correctly through SQLite
- Append-only semantics for ConversationTurn and AuditLog
- Upsert behavior for BudgetCategory, TodoItem, VendorMatchCache
- Query filtering (by session, by status, by agent)
- JSON serialization of nested structures
- Foreign key and uniqueness constraints
"""

from datetime import date, datetime

import pytest

from bella.memory.database import init_db_in_memory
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
    StyleProfile,
    TodoItem,
    TodoStatus,
    VendorMatchCache,
)
from bella.memory.sqlite_repositories import (
    SqliteAuditLogRepository,
    SqliteBudgetCategoryRepository,
    SqliteConversationTurnRepository,
    SqliteEvalRunRepository,
    SqlitePromptVersionRepository,
    SqliteSessionRepository,
    SqliteTodoItemRepository,
    SqliteVendorMatchCacheRepository,
)


@pytest.fixture()
def db_conn():
    """Provide a fresh in-memory SQLite database for each test."""
    conn = init_db_in_memory()
    yield conn
    conn.close()


@pytest.fixture()
def session_repo(db_conn):
    return SqliteSessionRepository(db_conn)


@pytest.fixture()
def turn_repo(db_conn):
    return SqliteConversationTurnRepository(db_conn)


@pytest.fixture()
def budget_repo(db_conn):
    return SqliteBudgetCategoryRepository(db_conn)


@pytest.fixture()
def todo_repo(db_conn):
    return SqliteTodoItemRepository(db_conn)


@pytest.fixture()
def vendor_cache_repo(db_conn):
    return SqliteVendorMatchCacheRepository(db_conn)


@pytest.fixture()
def prompt_repo(db_conn):
    return SqlitePromptVersionRepository(db_conn)


@pytest.fixture()
def eval_repo(db_conn):
    return SqliteEvalRunRepository(db_conn)


@pytest.fixture()
def audit_repo(db_conn):
    return SqliteAuditLogRepository(db_conn)


def _make_session(**kwargs) -> Session:
    """Helper to create a Session with sensible defaults."""
    defaults = {
        "couple_profile": CoupleProfile(
            names="Alice & Bob",
            total_budget=50000.0,
            style_profile=StyleProfile(aesthetic_tags=["classic"]),
        ),
    }
    defaults.update(kwargs)
    return Session(**defaults)


# ── SessionRepository ────────────────────────────────────────────────────


class TestSqliteSessionRepository:
    """Verify Session CRUD through SQLite."""

    @pytest.mark.asyncio
    async def test_create_and_get(self, session_repo) -> None:
        session = _make_session()
        created = await session_repo.create(session)
        assert created.id == session.id

        retrieved = await session_repo.get_by_id(session.id)
        assert retrieved is not None
        assert retrieved.id == session.id
        assert retrieved.couple_profile.names == "Alice & Bob"
        assert retrieved.couple_profile.total_budget == 50000.0
        assert retrieved.status == SessionStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_get_nonexistent_returns_none(self, session_repo) -> None:
        result = await session_repo.get_by_id("nonexistent-id")
        assert result is None

    @pytest.mark.asyncio
    async def test_update_status_and_profile(self, session_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        session.status = SessionStatus.IDLE
        session.couple_profile.location = "Manhattan, NY"
        await session_repo.update(session)

        retrieved = await session_repo.get_by_id(session.id)
        assert retrieved is not None
        assert retrieved.status == SessionStatus.IDLE
        assert retrieved.couple_profile.location == "Manhattan, NY"

    @pytest.mark.asyncio
    async def test_list_by_status(self, session_repo) -> None:
        s1 = _make_session()
        s2 = _make_session()
        s2.status = SessionStatus.CLOSED

        await session_repo.create(s1)
        await session_repo.create(s2)

        active = await session_repo.list_by_status("active")
        assert len(active) == 1
        assert active[0].id == s1.id

        closed = await session_repo.list_by_status("closed")
        assert len(closed) == 1
        assert closed[0].id == s2.id

    @pytest.mark.asyncio
    async def test_couple_profile_serialization_preserves_style_profile(self, session_repo) -> None:
        session = _make_session()
        session.couple_profile.style_profile = StyleProfile(
            aesthetic_tags=["boho", "modern"],
            color_palette=["sage green", "#FFD700"],
        )
        await session_repo.create(session)

        retrieved = await session_repo.get_by_id(session.id)
        assert retrieved is not None
        assert "boho" in retrieved.couple_profile.style_profile.aesthetic_tags
        assert "#FFD700" in retrieved.couple_profile.style_profile.color_palette


# ── ConversationTurnRepository ───────────────────────────────────────────


class TestSqliteConversationTurnRepository:
    """Verify ConversationTurn append-only persistence (§29)."""

    @pytest.mark.asyncio
    async def test_append_and_list(self, session_repo, turn_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        turn = ConversationTurn(
            session_id=session.id,
            speaker=Speaker.USER,
            content="I need a photographer",
            trace_id="trace-1",
        )
        await turn_repo.append(turn)

        turns = await turn_repo.list_by_session(session.id)
        assert len(turns) == 1
        assert turns[0].content == "I need a photographer"
        assert turns[0].speaker == Speaker.USER
        assert turns[0].trace_id == "trace-1"

    @pytest.mark.asyncio
    async def test_multiple_turns_ordered_by_timestamp(self, session_repo, turn_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        t1 = ConversationTurn(
            session_id=session.id,
            speaker=Speaker.USER,
            content="First message",
            timestamp=datetime(2027, 1, 1, 10, 0, 0),
        )
        t2 = ConversationTurn(
            session_id=session.id,
            speaker=Speaker.SYSTEM,
            content="Second message",
            timestamp=datetime(2027, 1, 1, 10, 0, 1),
            agents_dispatched=["vendor_agent"],
        )
        await turn_repo.append(t1)
        await turn_repo.append(t2)

        turns = await turn_repo.list_by_session(session.id)
        assert len(turns) == 2
        assert turns[0].content == "First message"
        assert turns[1].content == "Second message"
        assert turns[1].agents_dispatched == ["vendor_agent"]

    @pytest.mark.asyncio
    async def test_empty_session_returns_empty_list(self, session_repo, turn_repo) -> None:
        session = _make_session()
        await session_repo.create(session)
        turns = await turn_repo.list_by_session(session.id)
        assert turns == []


# ── BudgetCategoryRepository ────────────────────────────────────────────


class TestSqliteBudgetCategoryRepository:
    """Verify BudgetCategory CRUD through SQLite."""

    @pytest.mark.asyncio
    async def test_upsert_and_get(self, session_repo, budget_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        bc = BudgetCategory(
            session_id=session.id,
            category_name="photography",
            allocated_amount=5000.0,
            spent_amount=1000.0,
        )
        await budget_repo.upsert(bc)

        retrieved = await budget_repo.get_by_id(bc.id)
        assert retrieved is not None
        assert retrieved.category_name == "photography"
        assert retrieved.allocated_amount == 5000.0
        assert retrieved.spent_amount == 1000.0

    @pytest.mark.asyncio
    async def test_upsert_updates_existing(self, session_repo, budget_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        bc = BudgetCategory(
            session_id=session.id,
            category_name="venue",
            allocated_amount=15000.0,
        )
        await budget_repo.upsert(bc)

        bc.allocated_amount = 18000.0
        bc.vendor_ref = "v-venue-1"
        await budget_repo.upsert(bc)

        retrieved = await budget_repo.get_by_id(bc.id)
        assert retrieved is not None
        assert retrieved.allocated_amount == 18000.0
        assert retrieved.vendor_ref == "v-venue-1"

    @pytest.mark.asyncio
    async def test_list_by_session(self, session_repo, budget_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        for name in ["catering", "photography", "venue"]:
            bc = BudgetCategory(
                session_id=session.id,
                category_name=name,
                allocated_amount=5000.0,
            )
            await budget_repo.upsert(bc)

        categories = await budget_repo.list_by_session(session.id)
        assert len(categories) == 3
        # Ordered by category_name
        assert categories[0].category_name == "catering"

    @pytest.mark.asyncio
    async def test_delete(self, session_repo, budget_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        bc = BudgetCategory(
            session_id=session.id,
            category_name="cake",
            allocated_amount=800.0,
        )
        await budget_repo.upsert(bc)

        deleted = await budget_repo.delete(bc.id)
        assert deleted is True

        retrieved = await budget_repo.get_by_id(bc.id)
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_delete_nonexistent_returns_false(self, budget_repo) -> None:
        deleted = await budget_repo.delete("nonexistent-id")
        assert deleted is False

    @pytest.mark.asyncio
    async def test_get_nonexistent_returns_none(self, budget_repo) -> None:
        result = await budget_repo.get_by_id("nonexistent-id")
        assert result is None


# ── TodoItemRepository ──────────────────────────────────────────────────


class TestSqliteTodoItemRepository:
    """Verify TodoItem CRUD through SQLite."""

    @pytest.mark.asyncio
    async def test_upsert_and_get(self, session_repo, todo_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        item = TodoItem(
            session_id=session.id,
            title="Book venue",
            category="venue",
            due_date=date(2027, 1, 15),
        )
        await todo_repo.upsert(item)

        retrieved = await todo_repo.get_by_id(item.id)
        assert retrieved is not None
        assert retrieved.title == "Book venue"
        assert retrieved.due_date == date(2027, 1, 15)
        assert retrieved.status == TodoStatus.PENDING

    @pytest.mark.asyncio
    async def test_upsert_updates_status(self, session_repo, todo_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        item = TodoItem(session_id=session.id, title="Choose flowers")
        await todo_repo.upsert(item)

        item.status = TodoStatus.COMPLETED
        await todo_repo.upsert(item)

        retrieved = await todo_repo.get_by_id(item.id)
        assert retrieved is not None
        assert retrieved.status == TodoStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_depends_on_serialization(self, session_repo, todo_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        dep1 = TodoItem(session_id=session.id, title="Choose venue")
        dep2 = TodoItem(session_id=session.id, title="Choose caterer")
        item = TodoItem(
            session_id=session.id,
            title="Send invitations",
            depends_on=[dep1.id, dep2.id],
        )
        await todo_repo.upsert(dep1)
        await todo_repo.upsert(dep2)
        await todo_repo.upsert(item)

        retrieved = await todo_repo.get_by_id(item.id)
        assert retrieved is not None
        assert dep1.id in retrieved.depends_on
        assert dep2.id in retrieved.depends_on

    @pytest.mark.asyncio
    async def test_delete(self, session_repo, todo_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        item = TodoItem(session_id=session.id, title="Book DJ")
        await todo_repo.upsert(item)

        assert await todo_repo.delete(item.id) is True
        assert await todo_repo.get_by_id(item.id) is None

    @pytest.mark.asyncio
    async def test_list_by_session(self, session_repo, todo_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        for title in ["Task A", "Task B"]:
            await todo_repo.upsert(TodoItem(session_id=session.id, title=title))

        items = await todo_repo.list_by_session(session.id)
        assert len(items) == 2


# ── VendorMatchCacheRepository ──────────────────────────────────────────


class TestSqliteVendorMatchCacheRepository:
    """Verify VendorMatchCache CRUD through SQLite."""

    @pytest.mark.asyncio
    async def test_upsert_and_list(self, session_repo, vendor_cache_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        match = VendorMatchCache(
            session_id=session.id,
            vendor_id="v1",
            match_score=0.85,
            score_breakdown=ScoreBreakdown(
                budget_fit=0.9, style_fit=0.8, location_fit=0.85
            ),
        )
        await vendor_cache_repo.upsert(match)

        matches = await vendor_cache_repo.list_by_session(session.id)
        assert len(matches) == 1
        assert matches[0].match_score == 0.85
        assert matches[0].score_breakdown.budget_fit == 0.9
        assert matches[0].score_breakdown.style_fit == 0.8

    @pytest.mark.asyncio
    async def test_clear_session(self, session_repo, vendor_cache_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        for vid in ["v1", "v2", "v3"]:
            m = VendorMatchCache(
                session_id=session.id,
                vendor_id=vid,
                match_score=0.7,
                score_breakdown=ScoreBreakdown(
                    budget_fit=0.7, style_fit=0.7, location_fit=0.7
                ),
            )
            await vendor_cache_repo.upsert(m)

        removed = await vendor_cache_repo.clear_session(session.id)
        assert removed == 3

        matches = await vendor_cache_repo.list_by_session(session.id)
        assert matches == []

    @pytest.mark.asyncio
    async def test_upsert_updates_score(self, session_repo, vendor_cache_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        match = VendorMatchCache(
            session_id=session.id,
            vendor_id="v1",
            match_score=0.60,
            score_breakdown=ScoreBreakdown(
                budget_fit=0.6, style_fit=0.6, location_fit=0.6
            ),
        )
        await vendor_cache_repo.upsert(match)

        match.match_score = 0.90
        match.score_breakdown = ScoreBreakdown(
            budget_fit=0.95, style_fit=0.85, location_fit=0.9
        )
        await vendor_cache_repo.upsert(match)

        matches = await vendor_cache_repo.list_by_session(session.id)
        assert len(matches) == 1
        assert matches[0].match_score == 0.90
        assert matches[0].score_breakdown.budget_fit == 0.95


# ── PromptVersionRepository ─────────────────────────────────────────────


class TestSqlitePromptVersionRepository:
    """Verify PromptVersion persistence through SQLite."""

    @pytest.mark.asyncio
    async def test_create_and_get(self, prompt_repo) -> None:
        pv = PromptVersion(
            agent_owner="budget_agent",
            version_number=1,
            content_ref="prompts/versions/budget_v1.md",
            rationale="Initial prompt",
        )
        await prompt_repo.create(pv)

        retrieved = await prompt_repo.get_by_id(pv.id)
        assert retrieved is not None
        assert retrieved.agent_owner == "budget_agent"
        assert retrieved.version_number == 1
        assert retrieved.status == PromptVersionStatus.PROPOSED

    @pytest.mark.asyncio
    async def test_get_active_for_agent(self, prompt_repo) -> None:
        pv1 = PromptVersion(
            agent_owner="vendor_agent",
            version_number=1,
            content_ref="prompts/versions/vendor_v1.md",
            rationale="V1",
            status=PromptVersionStatus.DISCARDED,
        )
        pv2 = PromptVersion(
            agent_owner="vendor_agent",
            version_number=2,
            content_ref="prompts/versions/vendor_v2.md",
            rationale="V2",
            status=PromptVersionStatus.ACTIVE,
        )
        await prompt_repo.create(pv1)
        await prompt_repo.create(pv2)

        active = await prompt_repo.get_active_for_agent("vendor_agent")
        assert active is not None
        assert active.version_number == 2
        assert active.status == PromptVersionStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_no_active_returns_none(self, prompt_repo) -> None:
        pv = PromptVersion(
            agent_owner="timeline_agent",
            version_number=1,
            content_ref="prompts/versions/timeline_v1.md",
            rationale="Initial",
            status=PromptVersionStatus.PROPOSED,
        )
        await prompt_repo.create(pv)

        active = await prompt_repo.get_active_for_agent("timeline_agent")
        assert active is None

    @pytest.mark.asyncio
    async def test_list_by_agent(self, prompt_repo) -> None:
        for i in range(1, 4):
            pv = PromptVersion(
                agent_owner="budget_agent",
                version_number=i,
                content_ref=f"prompts/versions/budget_v{i}.md",
                rationale=f"Version {i}",
            )
            await prompt_repo.create(pv)

        versions = await prompt_repo.list_by_agent("budget_agent")
        assert len(versions) == 3
        assert versions[0].version_number == 1
        assert versions[2].version_number == 3

    @pytest.mark.asyncio
    async def test_update_status(self, prompt_repo) -> None:
        pv = PromptVersion(
            agent_owner="budget_agent",
            version_number=1,
            content_ref="prompts/versions/budget_v1.md",
            rationale="Test",
        )
        await prompt_repo.create(pv)

        updated = await prompt_repo.update_status(
            pv.id, "evaluated", eval_score=0.88
        )
        assert updated is not None
        assert updated.status == PromptVersionStatus.EVALUATED
        assert updated.eval_score == 0.88

    @pytest.mark.asyncio
    async def test_unique_agent_version(self, prompt_repo, db_conn) -> None:
        """Verify UNIQUE(agent_owner, version_number) constraint."""
        import sqlite3

        pv1 = PromptVersion(
            agent_owner="budget_agent",
            version_number=1,
            content_ref="prompts/versions/budget_v1.md",
            rationale="First",
        )
        await prompt_repo.create(pv1)

        pv2 = PromptVersion(
            agent_owner="budget_agent",
            version_number=1,
            content_ref="prompts/versions/budget_v1_dupe.md",
            rationale="Duplicate",
        )
        with pytest.raises(sqlite3.IntegrityError):
            await prompt_repo.create(pv2)


# ── EvalRunRepository ───────────────────────────────────────────────────


class TestSqliteEvalRunRepository:
    """Verify EvalRun persistence through SQLite."""

    @pytest.mark.asyncio
    async def test_create_and_list(self, prompt_repo, eval_repo) -> None:
        pv = PromptVersion(
            agent_owner="budget_agent",
            version_number=1,
            content_ref="prompts/versions/budget_v1.md",
            rationale="Test",
        )
        await prompt_repo.create(pv)

        run = EvalRun(
            prompt_version_id=pv.id,
            golden_set_version="v1.0",
            score_breakdown={"task_completion": 0.9, "groundedness": 0.85},
            passed_gate=True,
        )
        await eval_repo.create(run)

        runs = await eval_repo.list_by_prompt_version(pv.id)
        assert len(runs) == 1
        assert runs[0].passed_gate is True
        assert runs[0].score_breakdown["task_completion"] == 0.9

    @pytest.mark.asyncio
    async def test_list_all_with_limit(self, eval_repo) -> None:
        for i in range(5):
            run = EvalRun(
                golden_set_version="v1.0",
                score_breakdown={"score": float(i) / 5},
                passed_gate=i > 2,
            )
            await eval_repo.create(run)

        all_runs = await eval_repo.list_all(limit=3)
        assert len(all_runs) == 3


# ── AuditLogRepository ──────────────────────────────────────────────────


class TestSqliteAuditLogRepository:
    """Verify AuditLogEntry append-only persistence (§29)."""

    @pytest.mark.asyncio
    async def test_append_and_list_by_session(self, session_repo, audit_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        entry = AuditLogEntry(
            session_id=session.id,
            event_type="agent_handoff",
            payload={"from": "planner", "to": "budget_agent"},
            trace_id="trace-1",
        )
        await audit_repo.append(entry)

        entries = await audit_repo.list_by_session(session.id)
        assert len(entries) == 1
        assert entries[0].event_type == "agent_handoff"
        assert entries[0].payload["from"] == "planner"

    @pytest.mark.asyncio
    async def test_list_by_trace_id(self, session_repo, audit_repo) -> None:
        session = _make_session()
        await session_repo.create(session)

        for event in ["guardrail_trigger", "decision_gate"]:
            entry = AuditLogEntry(
                session_id=session.id,
                event_type=event,
                trace_id="trace-shared",
            )
            await audit_repo.append(entry)

        entries = await audit_repo.list_by_trace_id("trace-shared")
        assert len(entries) == 2

    @pytest.mark.asyncio
    async def test_session_nullable(self, audit_repo) -> None:
        """System-level events have no session_id."""
        entry = AuditLogEntry(
            event_type="system_startup",
            payload={"version": "0.1.0"},
        )
        await audit_repo.append(entry)
        # No crash — session_id FK is nullable
