"""Vendor recommendation and scoring value objects (§47, BR-5).

Every vendor recommendation carries: vendor, match_score, confidence,
reason, trade-offs, and missing_information. No bare scores.

All models are immutable Pydantic value objects. No business logic.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

from bella.memory.models import ScoreBreakdown, Vendor


class ConfidenceLevel(str, Enum):
    """Qualitative confidence assessment for a vendor match."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INSUFFICIENT = "insufficient"


class MissingInformation(BaseModel):
    """Describes what information is missing and how it affects scoring."""

    field_name: str = Field(description="The missing data field")
    impact: str = Field(description="How this missing data affects the recommendation")
    default_assumption: Optional[str] = Field(
        default=None,
        description="What assumption was made in the absence of data",
    )


class ScoringWeights(BaseModel):
    """Configurable weights for the scoring engine.

    These control how much each factor contributes to the final score.
    Weights are normalized to sum to 1.0 at scoring time.
    """

    budget_fit: float = Field(default=0.30, ge=0.0, le=1.0)
    location_fit: float = Field(default=0.25, ge=0.0, le=1.0)
    style_fit: float = Field(default=0.20, ge=0.0, le=1.0)
    rating: float = Field(default=0.15, ge=0.0, le=1.0)
    availability: float = Field(default=0.10, ge=0.0, le=1.0)

    @property
    def total(self) -> float:
        """Sum of all weights (for normalization)."""
        return (
            self.budget_fit + self.location_fit + self.style_fit
            + self.rating + self.availability
        )


class VendorScoreResult(BaseModel):
    """Complete scoring result for a single vendor (BR-5).

    Every score is decomposable into contributing factors.
    """

    vendor: Vendor
    match_score: float = Field(ge=0.0, le=1.0)
    breakdown: ScoreBreakdown
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel
    missing_info: list[MissingInformation] = Field(default_factory=list)


class VendorRecommendation(BaseModel):
    """A single vendor recommendation with full explanation (§47).

    Every recommendation includes: vendor, score, confidence,
    reason, trade-offs, and missing information.
    """

    vendor: Vendor
    match_score: float = Field(ge=0.0, le=1.0)
    rank: int = Field(ge=1, description="1-based rank in results")
    breakdown: ScoreBreakdown
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel
    reason: str = Field(description="Why this vendor is recommended")
    trade_offs: list[str] = Field(
        default_factory=list,
        description="Trade-offs the couple should consider",
    )
    missing_info: list[MissingInformation] = Field(
        default_factory=list,
        description="What information is missing and its impact",
    )
    differentiator: Optional[str] = Field(
        default=None,
        description=(
            "When scores are close, explains WHY this vendor "
            "ranked higher than the next one"
        ),
    )


class VendorSearchResult(BaseModel):
    """Complete vendor search result (§47).

    Returned by the search_vendors tool. Contains ranked
    recommendations plus metadata about the search.
    """

    recommendations: list[VendorRecommendation] = Field(default_factory=list)
    total_candidates: int = Field(ge=0, description="Vendors evaluated before filtering")
    total_returned: int = Field(ge=0, description="Vendors that passed the confidence floor")
    confidence_floor: float = Field(ge=0.0, le=1.0)
    search_criteria: dict[str, Any] = Field(
        default_factory=dict,
        description="The criteria used for this search",
    )
    warnings: list[str] = Field(default_factory=list)

    @property
    def has_results(self) -> bool:
        """Whether any vendors were returned."""
        return len(self.recommendations) > 0
