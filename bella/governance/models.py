"""Governance models (§52).

Immutable Pydantic value objects representing the output of 
Decision Engine gating evaluations.
"""

from pydantic import BaseModel, Field


class BudgetGateResult(BaseModel):
    """Result of evaluating a budget allocation (BR-1)."""

    is_approved: bool = Field(description="True if within thresholds.")
    is_overallocated: bool = Field(description="True if allocated > total.")
    allocated_amount: float
    total_budget: float
    reason: str = Field(description="Deterministic explanation of the decision.")


class VendorGateResult(BaseModel):
    """Result of evaluating a vendor recommendation confidence floor (Section 47)."""

    is_approved: bool = Field(description="True if confidence score meets the floor.")
    score: float = Field(description="The vendor's composite match score.")
    floor_required: float = Field(description="The minimum required score.")
    reason: str = Field(description="Explanation of the evaluation.")


class EvalGateResult(BaseModel):
    """Result of evaluating a Reflection Agent's prompt promotion (Section 37, 50)."""

    is_approved: bool = Field(description="True if strictly better than current.")
    new_score: float
    current_score: float
    reason: str = Field(description="Explanation (e.g., must be strictly greater).")
