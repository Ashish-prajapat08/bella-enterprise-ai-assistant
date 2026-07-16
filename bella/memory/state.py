"""Conversation State — the shared state object every agent reads/writes slices of (§53).

This is the single state object checkpointed by the Workflow Engine after
every node. Write access to each field is exclusive to its declared owner;
read access is unrestricted (§53).
"""

from __future__ import annotations

from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from bella.memory.models import (
    BudgetCategory,
    Citation,
    CoupleProfile,
    TodoItem,
    VendorMatchCache,
)


class ConversationState(BaseModel):
    """The single shared state object for a conversation turn (§53).

    Field ownership (write access):
    - ``session_id``, ``turn_count``, ``trace_id``: Workflow Engine
    - ``couple_profile``: Planner (initial), Budget/Vendor/Timeline (incremental)
    - ``budget_state``: Budget Agent only
    - ``todo_state``: Timeline Agent only
    - ``vendor_matches``: Vendor Agent only
    - ``citations``: Knowledge Agent only
    - ``agents_dispatched``, ``merged_reply_draft``: Planner only

    Read access is unrestricted. The Workflow Engine enforces write-slice
    discipline at its boundary (§51) — agents cannot write outside their
    declared slice.
    """

    # ── Workflow Engine owned ────────────────────────────────────────

    session_id: str = Field(
        default_factory=lambda: str(uuid4()),
        description="Session identity",
    )
    turn_count: int = Field(
        default=0,
        ge=0,
        description="Monotonically increasing turn counter",
    )
    trace_id: Optional[str] = Field(
        default=None,
        description="Per-turn correlation ID for observability (§36)",
    )

    # ── Planner owned (multi-writer exception for couple_profile) ────

    couple_profile: CoupleProfile = Field(
        default_factory=CoupleProfile,
        description="Accumulated Couple/StyleProfile attributes (§15)",
    )
    agents_dispatched: list[str] = Field(
        default_factory=list,
        description="Which domain agents acted this turn",
    )
    merged_reply_draft: Optional[str] = Field(
        default=None,
        description="Planner's merged reply across all dispatched agents",
    )

    # ── Budget Agent owned ───────────────────────────────────────────

    budget_state: list[BudgetCategory] = Field(
        default_factory=list,
        description="Current BudgetCategory records (Budget Agent exclusive write)",
    )

    # ── Timeline Agent owned ─────────────────────────────────────────

    todo_state: list[TodoItem] = Field(
        default_factory=list,
        description="Current TodoItem records (Timeline Agent exclusive write)",
    )

    # ── Vendor Agent owned ───────────────────────────────────────────

    vendor_matches: list[VendorMatchCache] = Field(
        default_factory=list,
        description="Current turn's match results (Vendor Agent exclusive write)",
    )

    # ── Knowledge Agent owned ────────────────────────────────────────

    citations: list[Citation] = Field(
        default_factory=list,
        description="Current turn's retrieved/cited documents (Knowledge Agent exclusive write)",
    )
