"""Deterministic vendor scoring engine (§47, BR-5, EG-5).

Every score is computed by pure functions — never by the LLM.
Scores are deterministic, reproducible, and decomposable into
contributing factors (budget_fit, location_fit, style_fit, rating).

Design principles:
- Pure functions: data in, data out, no side effects.
- Every scoring factor is independently testable.
- Missing data reduces confidence, not accuracy — the engine
  uses conservative assumptions and reports what's missing.
- Configuration-driven weights via ScoringWeights.
"""

from __future__ import annotations

from bella.agents.vendor.models import (
    ConfidenceLevel,
    MissingInformation,
    ScoringWeights,
    VendorScoreResult,
)
from bella.memory.models import CoupleProfile, ScoreBreakdown, Vendor


# ══════════════════════════════════════════════════════════════════════════
# Default scoring configuration
# ══════════════════════════════════════════════════════════════════════════

DEFAULT_WEIGHTS = ScoringWeights()


# ══════════════════════════════════════════════════════════════════════════
# Individual scoring factors
# ══════════════════════════════════════════════════════════════════════════


def compute_budget_fit(
    vendor: Vendor,
    budget_for_category: float | None,
) -> float:
    """Score how well a vendor's price range fits the budget (0.0-1.0).

    Scoring logic:
    - If no budget available: 0.5 (neutral — missing data)
    - If budget is within vendor's range: 1.0 (perfect fit)
    - If budget is above vendor's high end: 0.9 (can afford, surplus)
    - If budget is below vendor's low end: proportional reduction
      based on how far below (0.0 at 0% of low end)
    """
    if budget_for_category is None or budget_for_category <= 0:
        return 0.5  # Neutral — no budget info

    low = vendor.price_range_low
    high = vendor.price_range_high

    if low <= 0 and high <= 0:
        return 0.5  # No pricing data

    # Budget is within or above vendor's range
    if budget_for_category >= low:
        if budget_for_category <= high:
            return 1.0  # Perfect fit
        return 0.9  # Can afford, budget exceeds vendor price

    # Budget is below vendor's low end — proportional penalty
    if low > 0:
        ratio = budget_for_category / low
        return round(max(ratio, 0.0), 4)
    return 0.5


def compute_location_fit(
    vendor: Vendor,
    wedding_location: str | None,
) -> float:
    """Score how well a vendor's location matches the wedding location (0.0-1.0).

    Scoring logic:
    - If no wedding location: 0.5 (neutral — missing data)
    - Exact match (case-insensitive): 1.0
    - Partial match (one location is substring of other): 0.7
    - No match: 0.2 (vendor may still travel)
    """
    if not wedding_location:
        return 0.5  # Neutral — no location info

    vendor_loc = vendor.location.lower().strip()
    wedding_loc = wedding_location.lower().strip()

    if vendor_loc == wedding_loc:
        return 1.0  # Exact match

    if vendor_loc in wedding_loc or wedding_loc in vendor_loc:
        return 0.7  # Partial match (e.g., "Mumbai" in "South Mumbai")

    return 0.2  # No match — vendor may travel but distance is a factor


def compute_style_fit(
    vendor: Vendor,
    couple_aesthetic_tags: list[str],
) -> float:
    """Score how well a vendor's style matches the couple's preferences (0.0-1.0).

    Scoring logic:
    - If no style preferences OR no vendor style tags: 0.5 (neutral)
    - Score = proportion of couple's tags matched by vendor
    - Minimum floor of 0.3 (any vendor might still work)
    """
    if not couple_aesthetic_tags or not vendor.style_tags:
        return 0.5  # Neutral — no style data

    couple_set = {t.lower().strip() for t in couple_aesthetic_tags}
    vendor_set = {t.lower().strip() for t in vendor.style_tags}

    if not couple_set:
        return 0.5

    overlap = couple_set & vendor_set
    match_ratio = len(overlap) / len(couple_set)

    # Floor of 0.3 — any vendor might adapt to a style
    return round(max(match_ratio, 0.3), 4)


def compute_rating_score(vendor: Vendor) -> float:
    """Normalize vendor rating to 0.0-1.0 scale.

    Rating is on a 0-5 scale; simply divide by 5.
    """
    return round(vendor.rating / 5.0, 4)


def compute_availability_score(
    vendor: Vendor,
) -> float:
    """Score vendor availability (0.0-1.0).

    Since v1 uses static/mock data (§14), availability is inferred
    from the availability_window field:
    - Has availability info: 0.8 (assumed available)
    - No availability info: 0.5 (unknown)
    """
    if vendor.availability_window:
        return 0.8
    return 0.5


# ══════════════════════════════════════════════════════════════════════════
# Composite scoring
# ══════════════════════════════════════════════════════════════════════════


def score_vendor(
    vendor: Vendor,
    profile: CoupleProfile,
    budget_for_category: float | None = None,
    weights: ScoringWeights | None = None,
) -> VendorScoreResult:
    """Compute a complete, decomposable vendor score (BR-5).

    The final score is a weighted average of individual factors.
    Missing data reduces confidence, not score — the engine uses
    conservative assumptions and explicitly reports what's missing.

    Args:
        vendor: The vendor to score.
        profile: The couple's profile (location, style, budget).
        budget_for_category: Budget allocated for this vendor's category.
            If None, falls back to profile.total_budget / category count estimate.
        weights: Custom scoring weights. Defaults to DEFAULT_WEIGHTS.

    Returns:
        VendorScoreResult with decomposed score and confidence.
    """
    w = weights or DEFAULT_WEIGHTS
    missing: list[MissingInformation] = []

    # Compute individual factors
    budget = budget_for_category
    if budget is None and profile.total_budget is not None:
        # Rough estimate: divide total budget by typical category count
        budget = profile.total_budget / 6.0  # conservative estimate

    budget_score = compute_budget_fit(vendor, budget)
    location_score = compute_location_fit(vendor, profile.location)
    style_score = compute_style_fit(vendor, profile.style_profile.aesthetic_tags)
    rating_score = compute_rating_score(vendor)
    availability_score = compute_availability_score(vendor)

    # Track missing information
    if budget is None:
        missing.append(MissingInformation(
            field_name="budget",
            impact="Budget fit scored as neutral (0.5) — may miss affordability issues",
            default_assumption="No budget constraint applied",
        ))
    if not profile.location:
        missing.append(MissingInformation(
            field_name="location",
            impact="Location fit scored as neutral (0.5) — vendor proximity unknown",
            default_assumption="Any location accepted",
        ))
    if not profile.style_profile.aesthetic_tags:
        missing.append(MissingInformation(
            field_name="style_preferences",
            impact="Style fit scored as neutral (0.5) — aesthetic match unknown",
            default_assumption="No style preference applied",
        ))
    if not vendor.availability_window:
        missing.append(MissingInformation(
            field_name="vendor_availability",
            impact="Availability scored as neutral (0.5) — cannot confirm availability",
            default_assumption="Assumed potentially available",
        ))

    # Weighted composite score
    total_weight = w.total
    if total_weight == 0:
        total_weight = 1.0  # prevent division by zero

    weighted_score = (
        budget_score * w.budget_fit
        + location_score * w.location_fit
        + style_score * w.style_fit
        + rating_score * w.rating
        + availability_score * w.availability
    ) / total_weight

    final_score = round(min(max(weighted_score, 0.0), 1.0), 4)

    # Compute confidence based on data completeness
    confidence = _compute_confidence(missing)

    breakdown = ScoreBreakdown(
        budget_fit=round(budget_score, 4),
        style_fit=round(style_score, 4),
        location_fit=round(location_score, 4),
        relationship_bonus=0.0,  # §39 future feature
    )

    return VendorScoreResult(
        vendor=vendor,
        match_score=final_score,
        breakdown=breakdown,
        confidence=confidence,
        confidence_level=_confidence_level(confidence),
        missing_info=missing,
    )


def _compute_confidence(missing: list[MissingInformation]) -> float:
    """Compute confidence based on data completeness.

    Each missing field reduces confidence by a fixed amount.
    With 0 missing fields: 0.95 (never 1.0 — static data limitation)
    Each missing field: -0.10
    """
    base = 0.95
    penalty_per_missing = 0.10
    confidence = base - (len(missing) * penalty_per_missing)
    return round(max(confidence, 0.30), 4)


def _confidence_level(confidence: float) -> ConfidenceLevel:
    """Map numeric confidence to qualitative level."""
    if confidence >= 0.80:
        return ConfidenceLevel.HIGH
    if confidence >= 0.60:
        return ConfidenceLevel.MEDIUM
    if confidence >= 0.40:
        return ConfidenceLevel.LOW
    return ConfidenceLevel.INSUFFICIENT
