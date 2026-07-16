"""Deterministic budget calculation engine (§46, BR-1, BR-7, EG-5).

Every number shown to the user is computed here — never by the LLM.
This module contains pure functions that operate on BudgetCategory
records and CoupleProfile.total_budget.

Design principles:
- All arithmetic is deterministic and reproducible.
- No I/O, no LLM calls, no side effects.
- Functions take data in, return data out.
- Configuration-driven thresholds, not hardcoded magic numbers.
"""

from __future__ import annotations

from bella.agents.budget.models import (
    AllocationRecommendation,
    BudgetHealthStatus,
    BudgetRecommendation,
    BudgetSummary,
    CategorySummary,
    OverallocationResult,
)
from bella.memory.models import BudgetCategory


# ══════════════════════════════════════════════════════════════════════════
# Default category allocation percentages (configuration-driven, §46)
# ══════════════════════════════════════════════════════════════════════════

# Indian wedding category budget distribution guidelines.
# These are starting points — the engine adjusts based on the couple's
# actual categories and preferences. Source: industry averages.
DEFAULT_ALLOCATION_PERCENTAGES: dict[str, float] = {
    "venue": 25.0,
    "catering": 20.0,
    "photography": 12.0,
    "decoration": 10.0,
    "clothing": 10.0,
    "entertainment": 5.0,
    "invitations": 3.0,
    "makeup": 5.0,
    "transportation": 3.0,
    "gifts": 4.0,
    "miscellaneous": 3.0,
}

# Threshold at which a category's spending triggers a warning (% of allocated)
DEFAULT_SPENDING_WARNING_THRESHOLD: float = 80.0

# Threshold at which overallocation is flagged (% of total budget)
DEFAULT_OVERALLOCATION_TOLERANCE: float = 0.0  # zero tolerance by default


# ══════════════════════════════════════════════════════════════════════════
# Budget Summary
# ══════════════════════════════════════════════════════════════════════════


def compute_budget_summary(
    categories: list[BudgetCategory],
    total_budget: float | None,
) -> BudgetSummary:
    """Compute a complete budget summary from category records.

    All arithmetic is deterministic. Handles edge cases:
    - No categories → empty summary with NO_BUDGET_SET or HEALTHY
    - No total budget → summary based on allocations only
    - Overallocated → OVERALLOCATED status with amount
    """
    total_allocated = sum(c.allocated_amount for c in categories)
    total_spent = sum(c.spent_amount for c in categories)

    # Compute remaining and unallocated
    if total_budget is not None:
        unallocated = max(total_budget - total_allocated, 0.0)
        total_remaining = total_budget - total_allocated
        overallocation = max(total_allocated - total_budget, 0.0)
    else:
        unallocated = 0.0
        total_remaining = 0.0
        overallocation = 0.0

    # Compute per-category summaries
    cat_summaries = [
        _compute_category_summary(c, total_budget)
        for c in categories
    ]

    # Determine health status
    health = _determine_health(
        total_budget=total_budget,
        total_allocated=total_allocated,
        categories=categories,
    )

    return BudgetSummary(
        total_budget=total_budget,
        total_allocated=total_allocated,
        total_spent=total_spent,
        total_remaining=total_remaining,
        unallocated=unallocated,
        categories=cat_summaries,
        health=health,
        category_count=len(categories),
        overallocation_amount=overallocation,
    )


def _compute_category_summary(
    category: BudgetCategory,
    total_budget: float | None,
) -> CategorySummary:
    """Compute summary for a single category."""
    remaining = category.allocated_amount - category.spent_amount
    pct_of_total = (
        (category.allocated_amount / total_budget * 100.0)
        if total_budget and total_budget > 0
        else 0.0
    )
    pct_spent = (
        (category.spent_amount / category.allocated_amount * 100.0)
        if category.allocated_amount > 0
        else 0.0
    )

    return CategorySummary(
        category_name=category.category_name,
        allocated_amount=category.allocated_amount,
        spent_amount=category.spent_amount,
        remaining_amount=remaining,
        percentage_of_total=round(pct_of_total, 2),
        percentage_spent=round(pct_spent, 2),
        is_overspent=category.spent_amount > category.allocated_amount,
    )


def _determine_health(
    total_budget: float | None,
    total_allocated: float,
    categories: list[BudgetCategory],
) -> BudgetHealthStatus:
    """Determine overall budget health status."""
    if total_budget is None and len(categories) == 0:
        return BudgetHealthStatus.NO_BUDGET_SET

    if total_budget is not None and total_allocated > total_budget:
        return BudgetHealthStatus.OVERALLOCATED

    # Check for any overspent categories
    any_overspent = any(c.spent_amount > c.allocated_amount for c in categories)
    if any_overspent:
        return BudgetHealthStatus.WARNING

    # Check for high spending (>80% of any category)
    any_high_spending = any(
        c.allocated_amount > 0
        and (c.spent_amount / c.allocated_amount * 100.0) >= DEFAULT_SPENDING_WARNING_THRESHOLD
        for c in categories
    )
    if any_high_spending:
        return BudgetHealthStatus.WARNING

    return BudgetHealthStatus.HEALTHY


# ══════════════════════════════════════════════════════════════════════════
# Overallocation Check (BR-1)
# ══════════════════════════════════════════════════════════════════════════


def check_overallocation(
    categories: list[BudgetCategory],
    total_budget: float | None,
) -> OverallocationResult:
    """Check if budget allocations exceed the total budget (BR-1).

    This is a deterministic check — no tolerance, no rounding.
    Also identifies individually overspent categories.
    """
    total_allocated = sum(c.allocated_amount for c in categories)

    overallocated_categories = [
        c.category_name
        for c in categories
        if c.spent_amount > c.allocated_amount
    ]

    if total_budget is None:
        return OverallocationResult(
            is_overallocated=False,
            total_budget=None,
            total_allocated=total_allocated,
            overallocation_amount=0.0,
            overallocated_categories=overallocated_categories,
            recommendation=(
                "No total budget has been set. Consider setting an overall "
                "budget ceiling to track allocation health."
                if len(categories) > 0
                else None
            ),
        )

    overallocation_amount = max(total_allocated - total_budget, 0.0)
    is_overallocated = total_allocated > total_budget

    recommendation = None
    if is_overallocated:
        recommendation = (
            f"Total allocations ({total_allocated:,.0f}) exceed your budget "
            f"({total_budget:,.0f}) by {overallocation_amount:,.0f}. "
            f"Consider reducing allocations in larger categories or "
            f"increasing your overall budget."
        )

    return OverallocationResult(
        is_overallocated=is_overallocated,
        total_budget=total_budget,
        total_allocated=total_allocated,
        overallocation_amount=overallocation_amount,
        overallocated_categories=overallocated_categories,
        recommendation=recommendation,
    )


# ══════════════════════════════════════════════════════════════════════════
# Budget Allocation Recommendations
# ══════════════════════════════════════════════════════════════════════════


def recommend_allocations(
    total_budget: float,
    existing_categories: list[BudgetCategory] | None = None,
    requested_categories: list[str] | None = None,
    allocation_percentages: dict[str, float] | None = None,
) -> BudgetRecommendation:
    """Generate balanced allocation recommendations for a given budget.

    Uses configurable percentage-based distribution guidelines.
    Adjusts for existing allocations and requested categories.

    Args:
        total_budget: The overall budget ceiling.
        existing_categories: Already-allocated categories (to avoid
            overwriting user decisions).
        requested_categories: Specific categories the user asked about.
            If None, recommends all default categories.
        allocation_percentages: Custom percentage distribution. If None,
            uses DEFAULT_ALLOCATION_PERCENTAGES.

    Returns:
        BudgetRecommendation with per-category recommendations.
    """
    percentages = allocation_percentages or DEFAULT_ALLOCATION_PERCENTAGES
    existing = existing_categories or []
    existing_names = {c.category_name.lower() for c in existing}
    existing_total = sum(c.allocated_amount for c in existing)

    # Determine which categories to recommend for
    if requested_categories:
        target_categories = [c.lower() for c in requested_categories]
    else:
        # Recommend for all default categories not already allocated
        target_categories = [
            name for name in percentages
            if name not in existing_names
        ]

    # Budget available for new allocations
    available_budget = max(total_budget - existing_total, 0.0)

    # Compute recommendations
    allocations: list[AllocationRecommendation] = []
    total_recommended = 0.0

    # Sum of percentages for target categories (for proportional distribution)
    target_pct_sum = sum(
        percentages.get(cat, 5.0) for cat in target_categories
    )

    for cat_name in target_categories:
        default_pct = percentages.get(cat_name, 5.0)

        if target_pct_sum > 0:
            # Distribute available budget proportionally
            proportional_pct = default_pct / target_pct_sum
            recommended = round(available_budget * proportional_pct, 2)
            actual_pct = round(recommended / total_budget * 100.0, 2) if total_budget > 0 else 0.0
        else:
            recommended = 0.0
            actual_pct = 0.0

        confidence = _compute_allocation_confidence(
            cat_name, default_pct, percentages
        )

        trade_offs = _compute_trade_offs(
            cat_name, default_pct, actual_pct
        )

        allocations.append(AllocationRecommendation(
            category_name=cat_name,
            recommended_amount=recommended,
            recommended_percentage=actual_pct,
            reason=_allocation_reason(cat_name, default_pct),
            confidence=confidence,
            trade_offs=trade_offs,
        ))

        total_recommended += recommended

    # Warnings
    warnings: list[str] = []
    if total_recommended > available_budget and available_budget > 0:
        warnings.append(
            f"Recommended total ({total_recommended:,.0f}) exceeds "
            f"available budget ({available_budget:,.0f})."
        )
    if existing_total > 0:
        warnings.append(
            f"Existing allocations total {existing_total:,.0f}. "
            f"Recommendations are for the remaining {available_budget:,.0f}."
        )

    summary = (
        f"Recommended allocating {total_recommended:,.0f} across "
        f"{len(allocations)} categories from a total budget of "
        f"{total_budget:,.0f}."
    )

    return BudgetRecommendation(
        allocations=allocations,
        total_budget=total_budget,
        total_recommended=round(total_recommended, 2),
        summary=summary,
        warnings=warnings,
    )


def _compute_allocation_confidence(
    category_name: str,
    default_pct: float,
    percentages: dict[str, float],
) -> float:
    """Compute confidence for a category recommendation.

    Higher confidence for well-known categories with established
    industry benchmarks. Lower for custom/unknown categories.
    """
    if category_name in percentages:
        # Known category — confidence scales with how well-established it is
        if default_pct >= 15.0:
            return 0.85
        if default_pct >= 8.0:
            return 0.80
        return 0.75
    # Unknown category — lower confidence
    return 0.60


def _compute_trade_offs(
    category_name: str,
    default_pct: float,
    actual_pct: float,
) -> list[str]:
    """Compute trade-offs for a category recommendation."""
    trade_offs: list[str] = []

    if actual_pct < default_pct * 0.7:
        trade_offs.append(
            f"Allocating less than the typical {default_pct:.0f}% "
            f"may limit options for {category_name}."
        )
    if actual_pct > default_pct * 1.3:
        trade_offs.append(
            f"Allocating more than typical {default_pct:.0f}% for "
            f"{category_name} means less budget for other categories."
        )

    category_trade_offs: dict[str, str] = {
        "venue": "Venue is usually the largest expense; reducing it significantly limits location choices.",
        "catering": "Catering costs scale with guest count; smaller budgets may require a simpler menu.",
        "photography": "Photography is a lasting investment; lower budgets mean fewer hours or less experienced photographers.",
        "decoration": "Decoration can be creative at any budget; DIY elements can save significantly.",
        "entertainment": "Entertainment sets the mood; consider DJ vs. live band trade-offs.",
    }
    if category_name in category_trade_offs:
        trade_offs.append(category_trade_offs[category_name])

    return trade_offs


def _allocation_reason(category_name: str, default_pct: float) -> str:
    """Generate a reason for a category allocation."""
    return (
        f"Industry guidelines suggest allocating approximately "
        f"{default_pct:.0f}% of the total budget to {category_name}. "
        f"This recommendation is adjusted based on your available budget "
        f"and existing allocations."
    )


# ══════════════════════════════════════════════════════════════════════════
# Budget Optimization
# ══════════════════════════════════════════════════════════════════════════


def find_savings_opportunities(
    categories: list[BudgetCategory],
    total_budget: float | None,
) -> list[AllocationRecommendation]:
    """Identify categories where spending could be optimized.

    Returns recommendations for categories where:
    - Allocation is significantly above industry average
    - Spending is very low relative to allocation (potential reallocation)
    - The category has known cost-saving alternatives
    """
    if not categories or total_budget is None or total_budget <= 0:
        return []

    recommendations: list[AllocationRecommendation] = []

    for cat in categories:
        cat_lower = cat.category_name.lower()
        default_pct = DEFAULT_ALLOCATION_PERCENTAGES.get(cat_lower)
        actual_pct = cat.allocated_amount / total_budget * 100.0

        # Check if significantly overallocated vs. industry average
        if default_pct is not None and actual_pct > default_pct * 1.5:
            saved = cat.allocated_amount - (total_budget * default_pct / 100.0)
            recommendations.append(AllocationRecommendation(
                category_name=cat.category_name,
                recommended_amount=round(total_budget * default_pct / 100.0, 2),
                recommended_percentage=default_pct,
                reason=(
                    f"{cat.category_name} is allocated {actual_pct:.1f}% "
                    f"of your budget, which is above the typical "
                    f"{default_pct:.0f}%. Reducing to the guideline amount "
                    f"would free up {saved:,.0f} for other categories."
                ),
                confidence=0.70,
                trade_offs=[
                    f"Reducing {cat.category_name} budget may limit premium options.",
                    f"Potential savings of {saved:,.0f} could be reallocated.",
                ],
            ))

        # Check for underutilized allocations
        if (
            cat.allocated_amount > 0
            and cat.spent_amount == 0
            and cat.allocated_amount > total_budget * 0.1
        ):
            recommendations.append(AllocationRecommendation(
                category_name=cat.category_name,
                recommended_amount=cat.allocated_amount,
                recommended_percentage=actual_pct,
                reason=(
                    f"{cat.category_name} has {cat.allocated_amount:,.0f} "
                    f"allocated but nothing spent yet. Consider whether "
                    f"this amount is still appropriate."
                ),
                confidence=0.60,
                trade_offs=[
                    "Unspent allocations can be redistributed to priority categories.",
                    "However, you may be planning to spend this amount later.",
                ],
            ))

    return recommendations
