"""Budget analysis and recommendation models (§46).

These models carry the structured output of every budget operation.
Every recommendation includes: recommendation, reason, confidence,
and trade-offs — never a bare number without context.

All models are immutable Pydantic value objects. No business logic
lives here — that belongs in engine.py.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class BudgetHealthStatus(str, Enum):
    """Overall health of the budget."""

    HEALTHY = "healthy"
    WARNING = "warning"
    OVERALLOCATED = "overallocated"
    NO_BUDGET_SET = "no_budget_set"


class CategorySummary(BaseModel):
    """Summary of a single budget category."""

    category_name: str
    allocated_amount: float = Field(ge=0.0)
    spent_amount: float = Field(ge=0.0)
    remaining_amount: float = Field(description="allocated - spent")
    percentage_of_total: float = Field(
        ge=0.0,
        description="This category's allocation as % of total budget",
    )
    percentage_spent: float = Field(
        ge=0.0,
        description="Percentage of this category's allocation already spent",
    )
    is_overspent: bool = Field(
        description="Whether spent > allocated for this category",
    )


class BudgetSummary(BaseModel):
    """Complete budget summary with health analysis (§46).

    This is the primary output of ``get_budget_summary``.
    All numbers are deterministic — computed in engine.py, not by the LLM.
    """

    total_budget: Optional[float] = Field(
        default=None,
        description="Overall budget ceiling (from CoupleProfile)",
    )
    total_allocated: float = Field(
        ge=0.0,
        description="Sum of all category allocations",
    )
    total_spent: float = Field(
        ge=0.0,
        description="Sum of all category spent amounts",
    )
    total_remaining: float = Field(
        description="total_budget - total_allocated (or total_allocated - total_spent if no ceiling)",
    )
    unallocated: float = Field(
        description="total_budget - total_allocated (0.0 if no budget set)",
    )
    categories: list[CategorySummary] = Field(
        default_factory=list,
        description="Per-category breakdowns",
    )
    health: BudgetHealthStatus = Field(
        description="Overall budget health assessment",
    )
    category_count: int = Field(ge=0)
    overallocation_amount: float = Field(
        default=0.0,
        ge=0.0,
        description="Amount by which allocations exceed total budget (0 if within budget)",
    )


class AllocationRecommendation(BaseModel):
    """A single budget allocation recommendation (§46).

    Every recommendation includes reason, confidence, and trade-offs
    per the user's requirements.
    """

    category_name: str = Field(description="Which category this recommendation is for")
    recommended_amount: float = Field(ge=0.0, description="Suggested allocation")
    recommended_percentage: float = Field(
        ge=0.0,
        le=100.0,
        description="Suggested percentage of total budget",
    )
    reason: str = Field(description="Why this amount is recommended")
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence in this recommendation (0.0-1.0)",
    )
    trade_offs: list[str] = Field(
        default_factory=list,
        description="Trade-offs the couple should consider",
    )


class BudgetRecommendation(BaseModel):
    """Complete budget recommendation with all category allocations.

    Produced by the budget engine when the user asks for allocation
    advice or when overallocation is detected.
    """

    allocations: list[AllocationRecommendation] = Field(
        default_factory=list,
        description="Per-category recommendations",
    )
    total_budget: float = Field(ge=0.0)
    total_recommended: float = Field(ge=0.0)
    summary: str = Field(description="One-sentence summary of the recommendation")
    warnings: list[str] = Field(
        default_factory=list,
        description="Any warnings about the recommendation",
    )


class OverallocationResult(BaseModel):
    """Result of the overallocation check (BR-1).

    Deterministic: compares total_allocated vs total_budget.
    """

    is_overallocated: bool
    total_budget: Optional[float]
    total_allocated: float
    overallocation_amount: float = Field(
        ge=0.0,
        description="How much over budget (0 if within budget)",
    )
    overallocated_categories: list[str] = Field(
        default_factory=list,
        description="Categories that are individually overspent",
    )
    recommendation: Optional[str] = Field(
        default=None,
        description="Suggestion for resolving the overallocation",
    )
