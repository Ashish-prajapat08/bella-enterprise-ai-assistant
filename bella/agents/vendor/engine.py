"""Vendor ranking, filtering, and recommendation engine (§47).

Takes scored vendors and produces ranked, explained recommendations.
Handles:
- Sorting by score
- Filtering by confidence floor
- Generating per-vendor reasons and trade-offs
- Explaining score differences between close-ranked vendors
- Category-based filtering

All logic is deterministic.
"""

from __future__ import annotations

from bella.agents.vendor.models import (
    ConfidenceLevel,
    VendorRecommendation,
    VendorScoreResult,
    VendorSearchResult,
)
from bella.agents.vendor.scoring import score_vendor, DEFAULT_WEIGHTS, ScoringWeights
from bella.memory.models import BudgetCategory, CoupleProfile, Vendor, VendorCategory


# ══════════════════════════════════════════════════════════════════════════
# Vendor filtering
# ══════════════════════════════════════════════════════════════════════════


def filter_vendors_by_category(
    vendors: list[Vendor],
    category: VendorCategory | str,
) -> list[Vendor]:
    """Filter vendors by category."""
    if isinstance(category, str):
        try:
            category = VendorCategory(category.lower())
        except ValueError:
            return []

    return [v for v in vendors if v.category == category]


# ══════════════════════════════════════════════════════════════════════════
# Recommendation generation
# ══════════════════════════════════════════════════════════════════════════


def _generate_reason(result: VendorScoreResult) -> str:
    """Generate a human-readable reason for a vendor recommendation."""
    parts: list[str] = []

    b = result.breakdown
    v = result.vendor

    if b.budget_fit >= 0.9:
        parts.append("fits within your budget")
    elif b.budget_fit >= 0.7:
        parts.append("close to your budget range")
    elif b.budget_fit < 0.5:
        parts.append("may stretch your budget")

    if b.location_fit >= 0.9:
        parts.append(f"located in {v.location}")
    elif b.location_fit >= 0.7:
        parts.append(f"near your wedding area")

    if b.style_fit >= 0.7:
        parts.append("matches your style preferences")
    elif b.style_fit < 0.4:
        parts.append("style may differ from your preferences")

    if v.rating >= 4.5:
        parts.append(f"highly rated ({v.rating}/5)")
    elif v.rating >= 4.0:
        parts.append(f"well rated ({v.rating}/5)")

    if not parts:
        parts.append(f"rated {v.rating}/5 in {v.location}")

    return f"{v.name} — " + ", ".join(parts) + "."


def _generate_trade_offs(result: VendorScoreResult) -> list[str]:
    """Generate trade-offs for a vendor recommendation."""
    trade_offs: list[str] = []
    b = result.breakdown
    v = result.vendor

    if b.budget_fit < 0.5:
        trade_offs.append(
            f"Price range ({v.price_range_low:,.0f}-{v.price_range_high:,.0f}) "
            f"may exceed your allocated budget for {v.category.value}."
        )

    if b.location_fit < 0.5:
        trade_offs.append(
            f"{v.name} is based in {v.location}, which may require "
            f"travel arrangements or additional logistics costs."
        )

    if b.style_fit < 0.5:
        trade_offs.append(
            f"{v.name}'s style ({', '.join(v.style_tags) or 'unspecified'}) "
            f"may not fully align with your aesthetic preferences."
        )

    if not v.availability_window:
        trade_offs.append(
            "Availability has not been confirmed — recommend checking directly."
        )

    return trade_offs


def _generate_differentiator(
    current: VendorScoreResult,
    previous: VendorScoreResult | None,
) -> str | None:
    """Explain why this vendor ranks higher than the next closest.

    Only generated when scores are within 0.05 of each other.
    """
    if previous is None:
        return None

    score_diff = current.match_score - previous.match_score
    if abs(score_diff) > 0.05:
        return None  # Not close enough to need explanation

    # Identify which factor(s) gave this vendor the edge
    advantages: list[str] = []
    cb = current.breakdown
    pb = previous.breakdown

    if cb.budget_fit > pb.budget_fit + 0.05:
        advantages.append("better budget fit")
    if cb.location_fit > pb.location_fit + 0.05:
        advantages.append("closer location")
    if cb.style_fit > pb.style_fit + 0.05:
        advantages.append("stronger style match")
    if current.vendor.rating > previous.vendor.rating:
        advantages.append(
            f"higher rating ({current.vendor.rating} vs {previous.vendor.rating})"
        )

    if not advantages:
        advantages.append("marginal differences across factors")

    return (
        f"Ranked above {previous.vendor.name} (score difference: "
        f"{abs(score_diff):.3f}) due to {', '.join(advantages)}."
    )


def search_and_rank_vendors(
    vendors: list[Vendor],
    profile: CoupleProfile,
    category: VendorCategory | str | None = None,
    budget_for_category: float | None = None,
    budget_categories: list[BudgetCategory] | None = None,
    confidence_floor: float = 0.60,
    max_results: int = 5,
    weights: ScoringWeights | None = None,
) -> VendorSearchResult:
    """Score, rank, filter, and recommend vendors (§47).

    This is the primary entry point for vendor recommendations.

    Steps:
    1. Filter by category (if specified)
    2. Score each vendor deterministically
    3. Sort by match_score descending
    4. Filter by confidence floor
    5. Generate recommendations with reasons, trade-offs, and differentiators
    6. Return top N results

    Args:
        vendors: The vendor dataset to search.
        profile: The couple's profile.
        category: Vendor category to filter by (optional).
        budget_for_category: Budget allocated for this category (optional).
            Falls back to matching BudgetCategory or profile.total_budget estimate.
        budget_categories: Current budget allocations (to find category-specific budget).
        confidence_floor: Minimum confidence to include in results.
        max_results: Maximum number of recommendations to return.
        weights: Custom scoring weights.

    Returns:
        VendorSearchResult with ranked recommendations.
    """
    def _normalize_category(raw: str) -> VendorCategory:
        raw = raw.lower().strip()
        try:
            return VendorCategory(raw)
        except ValueError:
            pass
        
        cleaned = raw.replace(" artists", "").replace(" artist", "")
        if cleaned.endswith("ies"):
            cleaned = cleaned[:-3] + "y"
        elif cleaned.endswith("s") and not cleaned.endswith("ss"):
            cleaned = cleaned[:-1]
            
        try:
            return VendorCategory(cleaned)
        except ValueError:
            pass
            
        for cat in VendorCategory:
            if len(cleaned) >= 5 and (cat.value.startswith(cleaned[:5]) or cleaned.startswith(cat.value[:5])):
                return cat
                
        raise ValueError(raw)

    
    # Step 1: Filter by category
    filtered = vendors
    search_criteria: dict = {}

    if category is not None:
        if isinstance(category, str):
            search_criteria["category"] = category
            try:
                cat_enum = _normalize_category(category)
            except ValueError:
                return VendorSearchResult(
                    total_candidates=0,
                    total_returned=0,
                    confidence_floor=confidence_floor,
                    search_criteria=search_criteria,
                    warnings=[f"Unknown vendor category: '{category}'"],
                )
            filtered = filter_vendors_by_category(vendors, cat_enum)
        else:
            search_criteria["category"] = category.value
            filtered = filter_vendors_by_category(vendors, category)

    if profile.location:
        search_criteria["location"] = profile.location
    if profile.total_budget:
        search_criteria["total_budget"] = profile.total_budget

    total_candidates = len(filtered)

    # Resolve category budget
    effective_budget = budget_for_category
    if effective_budget is None and budget_categories and category:
        cat_name = category.value if isinstance(category, VendorCategory) else category
        for bc in budget_categories:
            if bc.category_name.lower() == cat_name.lower():
                effective_budget = bc.allocated_amount
                break

    # Step 2: Score each vendor
    scored: list[VendorScoreResult] = [
        score_vendor(v, profile, effective_budget, weights)
        for v in filtered
    ]

    # Step 3: Sort by score descending
    scored.sort(key=lambda r: r.match_score, reverse=True)

    # Step 4: Filter by confidence floor
    above_floor = [r for r in scored if r.confidence >= confidence_floor]

    # Step 5: Generate recommendations
    recommendations: list[VendorRecommendation] = []
    for i, result in enumerate(above_floor[:max_results]):
        previous = above_floor[i - 1] if i > 0 else None
        recommendations.append(VendorRecommendation(
            vendor=result.vendor,
            match_score=result.match_score,
            rank=i + 1,
            breakdown=result.breakdown,
            confidence=result.confidence,
            confidence_level=result.confidence_level,
            reason=_generate_reason(result),
            trade_offs=_generate_trade_offs(result),
            missing_info=result.missing_info,
            differentiator=_generate_differentiator(result, previous),
        ))

    # Warnings
    warnings: list[str] = []
    below_floor = len(scored) - len(above_floor)
    if below_floor > 0:
        warnings.append(
            f"{below_floor} vendor(s) excluded due to low confidence "
            f"(below {confidence_floor:.0%} floor). Providing more "
            f"details about your preferences would improve results."
        )
    if total_candidates == 0:
        if category:
            cat_name = category.value if isinstance(category, VendorCategory) else category
            warnings.append(f"No vendors found in category: {cat_name}")
        else:
            warnings.append("No vendors available in the dataset.")

    return VendorSearchResult(
        recommendations=recommendations,
        total_candidates=total_candidates,
        total_returned=len(recommendations),
        confidence_floor=confidence_floor,
        search_criteria=search_criteria,
        warnings=warnings,
    )
