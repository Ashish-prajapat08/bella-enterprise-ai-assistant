"""Unit tests for bella.memory.session_store — session lifecycle (§38, §54, §58).

Validates:
- Session creation and retrieval
- Session lifecycle transitions (active → idle → closed → reflected)
- State loading for session resume (US-6)
- State checkpointing (ConversationState → persistence)
- Conversation transcript append and retrieval
"""

from datetime import date

import pytest

from bella.container import Container
from bella.memory.models import (
    BudgetCategory,
    CoupleProfile,
    SessionStatus,
    Speaker,
    ConversationTurn,
    StyleProfile,
    TodoItem,
)
from bella.memory.state import ConversationState


@pytest.fixture()
def container():
    """Provide a Container with in-memory SQLite for test isolation."""
    c = Container.for_testing()
    yield c
    c.close()


@pytest.fixture()
def store(container):
    """Provide the session store from the test container."""
    return container.session_store


# ── Session Lifecycle (§54) ──────────────────────────────────────────────


class TestSessionLifecycle:
    """Verify session lifecycle transitions per §54."""

    @pytest.mark.asyncio
    async def test_create_session(self, store) -> None:
        session = await store.create_session()
        assert session.id
        assert session.status == SessionStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_get_session(self, store) -> None:
        created = await store.create_session()
        retrieved = await store.get_session(created.id)
        assert retrieved is not None
        assert retrieved.id == created.id

    @pytest.mark.asyncio
    async def test_get_nonexistent_session_returns_none(self, store) -> None:
        result = await store.get_session("nonexistent-id")
        assert result is None

    @pytest.mark.asyncio
    async def test_touch_session_updates_timestamp(self, store) -> None:
        session = await store.create_session()
        original_time = session.last_active_at

        touched = await store.touch_session(session.id)
        assert touched is not None
        assert touched.last_active_at >= original_time

    @pytest.mark.asyncio
    async def test_touch_idle_session_reactivates(self, store) -> None:
        session = await store.create_session()
        await store.mark_idle(session.id)

        touched = await store.touch_session(session.id)
        assert touched is not None
        assert touched.status == SessionStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_touch_nonexistent_returns_none(self, store) -> None:
        result = await store.touch_session("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_mark_idle(self, store) -> None:
        session = await store.create_session()
        idled = await store.mark_idle(session.id)
        assert idled is not None
        assert idled.status == SessionStatus.IDLE

    @pytest.mark.asyncio
    async def test_close_session(self, store) -> None:
        session = await store.create_session()
        closed = await store.close_session(session.id)
        assert closed is not None
        assert closed.status == SessionStatus.CLOSED

    @pytest.mark.asyncio
    async def test_mark_reflected(self, store) -> None:
        session = await store.create_session()
        await store.close_session(session.id)
        reflected = await store.mark_reflected(session.id)
        assert reflected is not None
        assert reflected.status == SessionStatus.REFLECTED

    @pytest.mark.asyncio
    async def test_full_lifecycle(self, store) -> None:
        """Verify the complete lifecycle: active → idle → active → closed → reflected."""
        session = await store.create_session()
        assert session.status == SessionStatus.ACTIVE

        idled = await store.mark_idle(session.id)
        assert idled.status == SessionStatus.IDLE

        touched = await store.touch_session(session.id)
        assert touched.status == SessionStatus.ACTIVE

        closed = await store.close_session(session.id)
        assert closed.status == SessionStatus.CLOSED

        reflected = await store.mark_reflected(session.id)
        assert reflected.status == SessionStatus.REFLECTED


# ── State Loading (§55, US-6) ────────────────────────────────────────────


class TestStateLoading:
    """Verify session resume loads persisted state (US-6)."""

    @pytest.mark.asyncio
    async def test_load_empty_session_state(self, store) -> None:
        session = await store.create_session()
        state = await store.load_conversation_state(session.id)
        assert state is not None
        assert state.session_id == session.id
        assert state.budget_state == []
        assert state.todo_state == []

    @pytest.mark.asyncio
    async def test_load_nonexistent_session_returns_none(self, store) -> None:
        state = await store.load_conversation_state("nonexistent")
        assert state is None

    @pytest.mark.asyncio
    async def test_load_state_with_budget_and_todos(self, store, container) -> None:
        session = await store.create_session()

        # Persist budget categories directly through repository
        bc1 = BudgetCategory(
            session_id=session.id,
            category_name="venue",
            allocated_amount=15000.0,
        )
        bc2 = BudgetCategory(
            session_id=session.id,
            category_name="photography",
            allocated_amount=5000.0,
        )
        await container.budget_repo.upsert(bc1)
        await container.budget_repo.upsert(bc2)

        # Persist todo items
        todo = TodoItem(
            session_id=session.id,
            title="Book venue",
            due_date=date(2027, 1, 15),
        )
        await container.todo_repo.upsert(todo)

        # Load state
        state = await store.load_conversation_state(session.id)
        assert state is not None
        assert len(state.budget_state) == 2
        assert len(state.todo_state) == 1
        assert state.todo_state[0].title == "Book venue"

    @pytest.mark.asyncio
    async def test_load_state_preserves_couple_profile(self, store, container) -> None:
        session = await store.create_session()

        # Update session's couple profile
        session.couple_profile = CoupleProfile(
            names="Alice & Bob",
            total_budget=50000.0,
            wedding_date=date(2027, 6, 15),
            style_profile=StyleProfile(aesthetic_tags=["classic", "elegant"]),
        )
        await container.session_repo.update(session)

        # Load state should include the profile
        state = await store.load_conversation_state(session.id)
        assert state is not None
        assert state.couple_profile.names == "Alice & Bob"
        assert state.couple_profile.total_budget == 50000.0
        assert "classic" in state.couple_profile.style_profile.aesthetic_tags


# ── State Persistence (§53 checkpointing) ────────────────────────────────


class TestStatePersistence:
    """Verify ConversationState checkpointing to persistence."""

    @pytest.mark.asyncio
    async def test_save_and_reload_state(self, store) -> None:
        session = await store.create_session()

        # Build a ConversationState with data
        state = ConversationState(
            session_id=session.id,
            turn_count=2,
            couple_profile=CoupleProfile(
                names="Charlie & Dana",
                total_budget=40000.0,
            ),
            budget_state=[
                BudgetCategory(
                    session_id=session.id,
                    category_name="catering",
                    allocated_amount=10000.0,
                    spent_amount=2000.0,
                ),
            ],
            todo_state=[
                TodoItem(
                    session_id=session.id,
                    title="Choose caterer",
                    category="catering",
                ),
            ],
        )
        await store.save_conversation_state(state)

        # Reload and verify
        loaded = await store.load_conversation_state(session.id)
        assert loaded is not None
        assert loaded.couple_profile.names == "Charlie & Dana"
        assert loaded.couple_profile.total_budget == 40000.0
        assert len(loaded.budget_state) == 1
        assert loaded.budget_state[0].category_name == "catering"
        assert loaded.budget_state[0].spent_amount == 2000.0
        assert len(loaded.todo_state) == 1
        assert loaded.todo_state[0].title == "Choose caterer"

    @pytest.mark.asyncio
    async def test_save_state_updates_couple_profile(self, store) -> None:
        session = await store.create_session()

        state = ConversationState(
            session_id=session.id,
            couple_profile=CoupleProfile(names="Eve & Frank"),
        )
        await store.save_conversation_state(state)

        updated_session = await store.get_session(session.id)
        assert updated_session is not None
        assert updated_session.couple_profile.names == "Eve & Frank"


# ── Conversation Transcript ─────────────────────────────────────────────


class TestConversationTranscript:
    """Verify transcript append and retrieval."""

    @pytest.mark.asyncio
    async def test_append_and_get_transcript(self, store) -> None:
        session = await store.create_session()

        turn1 = ConversationTurn(
            session_id=session.id,
            speaker=Speaker.USER,
            content="Help me find a photographer",
        )
        turn2 = ConversationTurn(
            session_id=session.id,
            speaker=Speaker.SYSTEM,
            content="I found several great options!",
            agents_dispatched=["vendor_agent"],
        )
        await store.append_turn(turn1)
        await store.append_turn(turn2)

        transcript = await store.get_transcript(session.id)
        assert len(transcript) == 2
        assert transcript[0].speaker == Speaker.USER
        assert transcript[1].speaker == Speaker.SYSTEM
        assert "vendor_agent" in transcript[1].agents_dispatched


# ── Session Listing ──────────────────────────────────────────────────────


class TestSessionListing:
    """Verify session listing by status."""

    @pytest.mark.asyncio
    async def test_list_active_sessions(self, store) -> None:
        await store.create_session()
        await store.create_session()

        active = await store.list_active_sessions()
        assert len(active) == 2

    @pytest.mark.asyncio
    async def test_list_idle_sessions(self, store) -> None:
        s1 = await store.create_session()
        await store.create_session()
        await store.mark_idle(s1.id)

        idle = await store.list_idle_sessions()
        assert len(idle) == 1
        assert idle[0].id == s1.id

    @pytest.mark.asyncio
    async def test_list_closed_sessions(self, store) -> None:
        s1 = await store.create_session()
        await store.close_session(s1.id)

        closed = await store.list_closed_sessions()
        assert len(closed) == 1
