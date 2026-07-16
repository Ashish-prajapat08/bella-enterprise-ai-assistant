"""Domain models — the single source of truth for BELLA's entity shapes (§30).

Models mirror the Wedding Ontology (§15) and Database Design (§29) exactly.
No fourth, undocumented representation of these entities is permitted
anywhere in the codebase (§30). Where the API response must omit internal
fields, the difference is a strict subset, never an addition (§28).

All models use Pydantic v2 for runtime validation and strong typing (§25).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


# ── Helper ────────────────────────────────────────────────────────────────


def _new_id() -> str:
    """Generate a time-sortable unique identifier."""
    return str(uuid4())


# ── Enums ─────────────────────────────────────────────────────────────────


class SessionStatus(str, Enum):
    """Session lifecycle states (§29, §54)."""

    ACTIVE = "active"
    IDLE = "idle"
    CLOSED = "closed"
    REFLECTED = "reflected"


class TodoStatus(str, Enum):
    """Todo item completion states."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    SKIPPED = "skipped"


class PromptVersionStatus(str, Enum):
    """Prompt version lifecycle states (§29, §42).

    Transitions: proposed → evaluated → active | discarded.
    Only the Decision Engine may transition to ``active`` (BR-6, §52).
    """

    PROPOSED = "proposed"
    EVALUATED = "evaluated"
    ACTIVE = "active"
    DISCARDED = "discarded"


class Speaker(str, Enum):
    """Identifies who produced a conversation turn."""

    USER = "user"
    SYSTEM = "system"


class VendorCategory(str, Enum):
    """Vendor categories supported by the system (FR-1, §15)."""

    PHOTOGRAPHY = "photography"
    FLORIST = "florist"
    VENUE = "venue"
    CATERING = "catering"
    CAKE = "cake"
    DRESS = "dress"
    DECORATION = "decoration"
    MAKEUP = "makeup"
    ENTERTAINMENT = "entertainment"
    TRANSPORTATION = "transportation"


# ── Domain Models (§15, §30) ─────────────────────────────────────────────


class StyleProfile(BaseModel):
    """Aesthetic preferences for a couple (§15)."""

    aesthetic_tags: list[str] = Field(
        default_factory=list,
        description="Style descriptors: boho, classic, modern, rustic, etc.",
    )
    color_palette: list[str] = Field(
        default_factory=list,
        description="Preferred color names or hex codes",
    )


class CoupleProfile(BaseModel):
    """Accumulated couple information gathered through conversation (§15, §53).

    Attributes are optional because they are accumulated progressively
    through natural conversation (§18), not demanded up front.
    """

    names: Optional[str] = Field(
        default=None,
        description="Couple's names as stated in conversation",
    )
    wedding_date: Optional[date] = Field(
        default=None,
        description="Target wedding date",
    )
    total_budget: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Overall budget ceiling in dollars",
    )
    style_profile: StyleProfile = Field(
        default_factory=StyleProfile,
        description="Accumulated aesthetic preferences",
    )
    location: Optional[str] = Field(
        default=None,
        description="Wedding location / region",
    )


class BudgetCategory(BaseModel):
    """A single budget line item within a couple's overall budget (§15, §29).

    Exclusively owned by the Budget Agent for writes (§53).
    """

    id: str = Field(default_factory=_new_id)
    session_id: str
    category_name: str = Field(
        description="e.g., photography, venue, catering",
    )
    allocated_amount: float = Field(
        ge=0.0,
        description="Dollar amount allocated to this category",
    )
    spent_amount: float = Field(
        default=0.0,
        ge=0.0,
        description="Dollar amount already spent/committed",
    )
    vendor_ref: Optional[str] = Field(
        default=None,
        description="ID of the chosen vendor for this category (nullable until decided)",
    )


class Vendor(BaseModel):
    """A vendor in the static dataset (§15).

    Vendor data is a static/mock dataset for v1 (§14, explicit non-goal).
    """

    id: str = Field(default_factory=_new_id)
    category: VendorCategory
    name: str
    price_range_low: float = Field(ge=0.0)
    price_range_high: float = Field(ge=0.0)
    style_tags: list[str] = Field(default_factory=list)
    location: str
    rating: float = Field(ge=0.0, le=5.0)
    availability_window: Optional[str] = Field(
        default=None,
        description="Human-readable availability description",
    )

    @field_validator("price_range_high")
    @classmethod
    def _high_ge_low(cls, v: float, info: object) -> float:
        """Validate that price_range_high >= price_range_low."""
        data = info.data if hasattr(info, "data") else {}
        low = data.get("price_range_low")
        if low is not None and v < low:
            raise ValueError(
                f"price_range_high ({v}) must be >= price_range_low ({low})"
            )
        return v


class ScoreBreakdown(BaseModel):
    """Decomposed vendor match score per BR-5.

    Every score shown to the user must be decomposable into contributing
    factors — a bare numeric score is not permitted.
    """

    budget_fit: float = Field(ge=0.0, le=1.0)
    style_fit: float = Field(ge=0.0, le=1.0)
    location_fit: float = Field(ge=0.0, le=1.0)
    relationship_bonus: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Bonus from vendor relationship graph (§39)",
    )


class VendorMatchCache(BaseModel):
    """Cached vendor match result within a session (§29).

    Exclusively owned by the Vendor Agent for writes (§53).
    """

    id: str = Field(default_factory=_new_id)
    session_id: str
    vendor_id: str
    match_score: float = Field(ge=0.0, le=1.0)
    score_breakdown: ScoreBreakdown
    computed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class TodoItem(BaseModel):
    """A planning milestone / to-do item (§15, §29).

    Exclusively owned by the Timeline Agent for writes (§53).
    Dependency list is validated acyclic on write (BR-4) — that validation
    is the Timeline Agent's responsibility, not this model's.
    """

    id: str = Field(default_factory=_new_id)
    session_id: str
    title: str
    category: Optional[str] = Field(
        default=None,
        description="e.g., venue, catering — ties to VendorCategory loosely",
    )
    due_date: Optional[date] = Field(default=None)
    status: TodoStatus = Field(default=TodoStatus.PENDING)
    depends_on: list[str] = Field(
        default_factory=list,
        description="List of TodoItem IDs this item depends on (DAG, no cycles — BR-4)",
    )


class ConversationTurn(BaseModel):
    """A single turn in the conversation transcript (§15, §29).

    Append-only — no update or delete path is exposed at the repository
    layer (§29). One row per turn.
    """

    id: str = Field(default_factory=_new_id)
    session_id: str
    speaker: Speaker
    content: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    agents_dispatched: list[str] = Field(
        default_factory=list,
        description="Which domain agents acted this turn",
    )
    trace_id: Optional[str] = Field(
        default=None,
        description="Correlation ID for observability (§36)",
    )


class KnowledgeDocument(BaseModel):
    """A curated knowledge article or checklist (§15).

    Part of the Knowledge Agent's static corpus (§39), not persisted
    in SQLite — stored in the vector/BM25 index. Included in domain
    models for completeness per §30.
    """

    id: str = Field(default_factory=_new_id)
    title: str
    body: str
    tags: list[str] = Field(default_factory=list)
    source: str = Field(description="Origin URL or document reference")
    publish_context: str = Field(
        description="Planning stage: '12-months-out', 'budgeting', etc.",
    )


class Citation(BaseModel):
    """A reference to a retrieved knowledge document in a response (§28)."""

    document_id: str
    title: str
    relevance_score: float = Field(ge=0.0, le=1.0)


class PromptVersion(BaseModel):
    """A versioned agent prompt (§15, §29, §42).

    Status transitions are governed by the Decision Engine (BR-6, §52).
    Content is stored as a file reference, not inline (§42).
    """

    id: str = Field(default_factory=_new_id)
    agent_owner: str = Field(description="Agent name this prompt belongs to")
    version_number: int = Field(ge=1)
    content_ref: str = Field(
        description="File path to the prompt file (not inline content — §42)",
    )
    rationale: str = Field(
        description="Written explanation for why this version was proposed",
    )
    eval_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Score from the evaluation harness (§37), null until evaluated",
    )
    status: PromptVersionStatus = Field(default=PromptVersionStatus.PROPOSED)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class EvalRun(BaseModel):
    """A single evaluation run against the golden conversation set (§29, §37).

    Records the outcome of evaluating a prompt version (or a full system
    build) against the golden set, including whether it passed the
    Decision Engine's gate.
    """

    id: str = Field(default_factory=_new_id)
    prompt_version_id: Optional[str] = Field(
        default=None,
        description="FK to PromptVersion (nullable for system-level evals)",
    )
    golden_set_version: str = Field(
        description="Version identifier of the golden conversation set used",
    )
    score_breakdown: dict[str, float] = Field(
        default_factory=dict,
        description="Dimension → score mapping (e.g., task_completion, groundedness)",
    )
    passed_gate: bool = Field(
        description="Whether this run cleared the Decision Engine's eval threshold",
    )
    run_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AuditLogEntry(BaseModel):
    """An immutable, append-only audit log entry (§29).

    Every decision point, guardrail trigger, admin action, and state
    override is recorded here. No update or delete path exists (§29).
    """

    id: str = Field(default_factory=_new_id)
    session_id: Optional[str] = Field(
        default=None,
        description="Session context (nullable for system-level events)",
    )
    event_type: str = Field(
        description="Structured event type: agent_handoff, guardrail_trigger, etc.",
    )
    payload: dict = Field(
        default_factory=dict,
        description="Structured event data (JSON-serializable)",
    )
    trace_id: Optional[str] = Field(
        default=None,
        description="Correlation ID for observability",
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Session(BaseModel):
    """A planning session (§29, §54).

    Lifecycle: active → idle → closed → reflected.
    """

    id: str = Field(default_factory=_new_id)
    couple_profile: CoupleProfile = Field(default_factory=CoupleProfile)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    last_active_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    status: SessionStatus = Field(default=SessionStatus.ACTIVE)
