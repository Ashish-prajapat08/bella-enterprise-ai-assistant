"""Repository interfaces — abstract contracts for persistence (§33, §55).

Every repository is defined as an abstract base class so that:
1. Agents depend on the interface, never the implementation (§33).
2. Tests can substitute fakes without monkey-patching (§58).
3. The SQLite→Postgres swap (§56) touches only implementations.

These interfaces are the persistence contracts. They are frozen and
must match §29 (Database Design) exactly.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from bella.memory.models import (
    AuditLogEntry,
    BudgetCategory,
    ConversationTurn,
    EvalRun,
    PromptVersion,
    Session,
    TodoItem,
    VendorMatchCache,
)


class SessionRepository(ABC):
    """Persistence contract for Session entities (§29)."""

    @abstractmethod
    async def create(self, session: Session) -> Session:
        """Persist a new session."""

    @abstractmethod
    async def get_by_id(self, session_id: str) -> Optional[Session]:
        """Retrieve a session by ID, or None if not found."""

    @abstractmethod
    async def update(self, session: Session) -> Session:
        """Update an existing session's mutable fields (status, last_active_at, couple_profile)."""

    @abstractmethod
    async def list_by_status(self, status: str) -> list[Session]:
        """List all sessions with the given status."""


class ConversationTurnRepository(ABC):
    """Persistence contract for ConversationTurn entities (§29).

    Append-only — no update or delete path is exposed (§29).
    """

    @abstractmethod
    async def append(self, turn: ConversationTurn) -> ConversationTurn:
        """Append a new conversation turn. Append-only; no update/delete."""

    @abstractmethod
    async def list_by_session(self, session_id: str) -> list[ConversationTurn]:
        """Retrieve all turns for a session, ordered by timestamp."""


class BudgetCategoryRepository(ABC):
    """Persistence contract for BudgetCategory entities (§29)."""

    @abstractmethod
    async def upsert(self, category: BudgetCategory) -> BudgetCategory:
        """Create or update a budget category."""

    @abstractmethod
    async def get_by_id(self, category_id: str) -> Optional[BudgetCategory]:
        """Retrieve a single budget category by ID."""

    @abstractmethod
    async def list_by_session(self, session_id: str) -> list[BudgetCategory]:
        """Retrieve all budget categories for a session."""

    @abstractmethod
    async def delete(self, category_id: str) -> bool:
        """Delete a budget category. Returns True if deleted, False if not found."""


class TodoItemRepository(ABC):
    """Persistence contract for TodoItem entities (§29)."""

    @abstractmethod
    async def upsert(self, item: TodoItem) -> TodoItem:
        """Create or update a todo item."""

    @abstractmethod
    async def get_by_id(self, item_id: str) -> Optional[TodoItem]:
        """Retrieve a single todo item by ID."""

    @abstractmethod
    async def list_by_session(self, session_id: str) -> list[TodoItem]:
        """Retrieve all todo items for a session."""

    @abstractmethod
    async def delete(self, item_id: str) -> bool:
        """Delete a todo item. Returns True if deleted, False if not found."""


class VendorMatchCacheRepository(ABC):
    """Persistence contract for VendorMatchCache entities (§29)."""

    @abstractmethod
    async def upsert(self, match: VendorMatchCache) -> VendorMatchCache:
        """Create or update a cached vendor match."""

    @abstractmethod
    async def list_by_session(self, session_id: str) -> list[VendorMatchCache]:
        """Retrieve all cached vendor matches for a session."""

    @abstractmethod
    async def clear_session(self, session_id: str) -> int:
        """Remove all cached matches for a session. Returns count removed."""


class PromptVersionRepository(ABC):
    """Persistence contract for PromptVersion entities (§29, §42).

    Note: setting status to ``active`` must go through the Decision Engine's
    eval gate (BR-6, §52). This repository provides the raw persistence
    operation; the gate enforcement is the Decision Engine's responsibility.
    """

    @abstractmethod
    async def create(self, version: PromptVersion) -> PromptVersion:
        """Persist a new prompt version."""

    @abstractmethod
    async def get_by_id(self, version_id: str) -> Optional[PromptVersion]:
        """Retrieve a prompt version by ID."""

    @abstractmethod
    async def get_active_for_agent(self, agent_owner: str) -> Optional[PromptVersion]:
        """Retrieve the currently active prompt version for an agent."""

    @abstractmethod
    async def list_by_agent(self, agent_owner: str) -> list[PromptVersion]:
        """List all prompt versions for an agent, ordered by version_number."""

    @abstractmethod
    async def update_status(
        self, version_id: str, status: str, eval_score: Optional[float] = None
    ) -> Optional[PromptVersion]:
        """Update a prompt version's status and optionally its eval_score."""


class EvalRunRepository(ABC):
    """Persistence contract for EvalRun entities (§29, §37)."""

    @abstractmethod
    async def create(self, run: EvalRun) -> EvalRun:
        """Persist a new evaluation run."""

    @abstractmethod
    async def list_by_prompt_version(self, prompt_version_id: str) -> list[EvalRun]:
        """List all eval runs for a given prompt version."""

    @abstractmethod
    async def list_all(self, limit: int = 50) -> list[EvalRun]:
        """List recent eval runs, most recent first."""


class AuditLogRepository(ABC):
    """Persistence contract for AuditLogEntry entities (§29).

    Append-only, immutable — no update or delete path exists (§29).
    """

    @abstractmethod
    async def append(self, entry: AuditLogEntry) -> AuditLogEntry:
        """Append a new audit log entry. Append-only; no update/delete."""

    @abstractmethod
    async def list_by_session(self, session_id: str) -> list[AuditLogEntry]:
        """Retrieve all audit entries for a session, ordered by created_at."""

    @abstractmethod
    async def list_by_trace_id(self, trace_id: str) -> list[AuditLogEntry]:
        """Retrieve all audit entries sharing a trace_id."""
