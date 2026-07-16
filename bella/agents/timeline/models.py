"""Timeline risk, health, and recommendation models (§48).

Every recommendation MUST contain: recommendation, reason, risk_level,
confidence, dependencies, and suggested_next_action.

All models are immutable Pydantic value objects. No business logic.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from bella.memory.models import TodoItem


class RiskLevel(str, Enum):
    """Qualitative assessment of planning risk."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class TimelineRisk(BaseModel):
    """A specific risk identified in the timeline (e.g., missing prerequisite)."""

    risk_type: str = Field(description="e.g., 'missing_prerequisite', 'scheduling_conflict'")
    level: RiskLevel
    description: str = Field(description="Human-readable explanation of the risk")
    impacted_item_ids: list[str] = Field(description="IDs of TodoItems affected")
    mitigation: str = Field(description="Suggested action to resolve the risk")


class TimelineHealth(BaseModel):
    """Overall health assessment of the project timeline."""

    is_healthy: bool = Field(description="True if no HIGH or CRITICAL risks exist")
    total_items: int = Field(ge=0)
    completed_items: int = Field(ge=0)
    critical_path_ids: list[str] = Field(
        default_factory=list,
        description="IDs of items on the critical path (longest dependency chain)",
    )
    risks: list[TimelineRisk] = Field(default_factory=list)


class MilestoneRecommendation(BaseModel):
    """A single milestone to be added to the timeline."""

    title: str
    category: Optional[str] = None
    depends_on_categories: list[str] = Field(
        default_factory=list,
        description="Categories that must be completed before this",
    )
    days_before_wedding: Optional[int] = Field(
        default=None,
        description="Target completion timeline relative to wedding date",
    )
    reason: str


class TimelineRecommendation(BaseModel):
    """A complete timeline recommendation with full explanation (§48).

    Every recommendation must contain specific required fields to act
    as a decision-support system, not just a checklist.
    """

    recommendation: str = Field(description="The core suggestion (e.g., 'Finalize venue immediately')")
    reason: str = Field(description="Why this is recommended now")
    risk_level: RiskLevel = Field(description="Risk if this recommendation is ignored")
    confidence: float = Field(ge=0.0, le=1.0)
    dependencies: list[str] = Field(
        default_factory=list,
        description="Titles of items that must happen first, or are blocked by this",
    )
    suggested_next_action: str = Field(description="Concrete next step for the couple")
    new_milestones: list[MilestoneRecommendation] = Field(
        default_factory=list,
        description="Specific TodoItems to add to the state",
    )


class DependencyValidationResult(BaseModel):
    """Result of DAG validation for timeline items (BR-4)."""

    is_valid: bool
    has_cycles: bool
    cycle_path: list[str] = Field(
        default_factory=list,
        description="IDs forming the cycle, if any",
    )
    missing_dependencies: list[str] = Field(
        default_factory=list,
        description="IDs referenced in depends_on that do not exist",
    )
