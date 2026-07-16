"""Session store — high-level session lifecycle management (§38, §54, §55).

The SessionStore is the coordination layer between the Workflow Engine
(which manages per-turn ConversationState) and the persistence layer
(which owns durable cross-session storage). It handles:

- Creating new sessions
- Resuming existing sessions (loading couple_profile, budget, todo state)
- Persisting state after each turn (checkpointing)
- Managing session lifecycle transitions (§54)

This is the single entry point that agents and the Workflow Engine use
for session persistence. It delegates to individual repositories — it
never touches SQLite directly.
"""

from __future__ import annotations

from datetime import UTC, datetime

from bella.memory.models import (
    BudgetCategory,
    ConversationTurn,
    Session,
    SessionStatus,
    TodoItem,
)
from bella.memory.repositories import (
    AuditLogRepository,
    BudgetCategoryRepository,
    ConversationTurnRepository,
    SessionRepository,
    TodoItemRepository,
    VendorMatchCacheRepository,
)
from bella.memory.state import ConversationState


class SessionStore:
    """Coordinates session lifecycle and state persistence (§38, §54, §55).

    Wraps the individual repositories into a cohesive session-management
    API. The Workflow Engine checkpoints ConversationState through this
    store after every node (§53).

    Dependencies are injected through the constructor (§33) — never
    through globals or imports.
    """

    def __init__(
        self,
        session_repo: SessionRepository,
        turn_repo: ConversationTurnRepository,
        budget_repo: BudgetCategoryRepository,
        todo_repo: TodoItemRepository,
        vendor_cache_repo: VendorMatchCacheRepository,
        audit_repo: AuditLogRepository,
    ) -> None:
        self._sessions = session_repo
        self._turns = turn_repo
        self._budgets = budget_repo
        self._todos = todo_repo
        self._vendor_cache = vendor_cache_repo
        self._audit = audit_repo

    # ── Session Lifecycle (§54) ──────────────────────────────────────

    async def create_session(self) -> Session:
        """Create and persist a new active session.

        Returns the newly created Session with a generated ID,
        empty couple_profile, and status=active.
        """
        session = Session()
        return await self._sessions.create(session)

    async def get_session(self, session_id: str) -> Session | None:
        """Retrieve a session by ID, or None if not found."""
        return await self._sessions.get_by_id(session_id)

    async def touch_session(self, session_id: str) -> Session | None:
        """Update a session's last_active_at to now and set status to active.

        Used on every inbound turn to keep the session alive (§54).
        """
        session = await self._sessions.get_by_id(session_id)
        if session is None:
            return None
        session.last_active_at = datetime.now(UTC)
        if session.status == SessionStatus.IDLE:
            session.status = SessionStatus.ACTIVE
        return await self._sessions.update(session)

    async def close_session(self, session_id: str) -> Session | None:
        """Transition a session to closed status (§54)."""
        session = await self._sessions.get_by_id(session_id)
        if session is None:
            return None
        session.status = SessionStatus.CLOSED
        session.last_active_at = datetime.now(UTC)
        return await self._sessions.update(session)

    async def mark_idle(self, session_id: str) -> Session | None:
        """Transition a session to idle status (§54)."""
        session = await self._sessions.get_by_id(session_id)
        if session is None:
            return None
        session.status = SessionStatus.IDLE
        return await self._sessions.update(session)

    async def mark_reflected(self, session_id: str) -> Session | None:
        """Transition a session to reflected status after Reflection Agent processes it (§54)."""
        session = await self._sessions.get_by_id(session_id)
        if session is None:
            return None
        session.status = SessionStatus.REFLECTED
        return await self._sessions.update(session)

    # ── State Loading (§55, US-6) ────────────────────────────────────

    async def load_conversation_state(self, session_id: str) -> ConversationState | None:
        """Load a full ConversationState from persisted data for session resume.

        Loads couple_profile, budget_state, and todo_state from persistence
        so a returning user is not asked to repeat themselves (US-6, §18).
        Vendor matches and citations are NOT loaded — they are per-turn (§53).
        """
        session = await self._sessions.get_by_id(session_id)
        if session is None:
            return None

        budget_categories = await self._budgets.list_by_session(session_id)
        todo_items = await self._todos.list_by_session(session_id)

        return ConversationState(
            session_id=session.id,
            couple_profile=session.couple_profile,
            budget_state=budget_categories,
            todo_state=todo_items,
        )

    # ── State Persistence (§53 checkpointing) ────────────────────────

    async def save_conversation_state(self, state: ConversationState) -> None:
        """Persist the mutable slices of ConversationState after a turn.

        This is the checkpoint operation the Workflow Engine calls after
        every node (§53). It persists:
        - couple_profile → Session.couple_profile
        - budget_state → BudgetCategory rows
        - todo_state → TodoItem rows

        Vendor matches and citations are per-turn and handled separately.
        """
        # Update the session's couple_profile and last_active_at
        session = await self._sessions.get_by_id(state.session_id)
        if session is not None:
            session.couple_profile = state.couple_profile
            session.last_active_at = datetime.now(UTC)
            await self._sessions.update(session)

        # Persist budget categories
        for category in state.budget_state:
            await self._budgets.upsert(category)

        # Persist todo items
        for item in state.todo_state:
            await self._todos.upsert(item)

    async def append_turn(self, turn: ConversationTurn) -> ConversationTurn:
        """Append a conversation turn to the transcript (§29, append-only)."""
        return await self._turns.append(turn)

    async def get_transcript(self, session_id: str) -> list[ConversationTurn]:
        """Retrieve the full conversation transcript for a session."""
        return await self._turns.list_by_session(session_id)

    # ── Convenience Accessors ────────────────────────────────────────

    async def list_active_sessions(self) -> list[Session]:
        """List all currently active sessions."""
        return await self._sessions.list_by_status(SessionStatus.ACTIVE.value)

    async def list_idle_sessions(self) -> list[Session]:
        """List all idle sessions (candidates for timeout → close)."""
        return await self._sessions.list_by_status(SessionStatus.IDLE.value)

    async def list_closed_sessions(self) -> list[Session]:
        """List all closed sessions (candidates for reflection)."""
        return await self._sessions.list_by_status(SessionStatus.CLOSED.value)
