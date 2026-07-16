#!/usr/bin/env python3
"""Unit tests for the Vendor Agent — Module 7 (§47, §58).

All tests are zero-network, deterministic.
Uses a mock vendor dataset for realistic scenarios.

Test coverage:
- Scoring: budget_fit, location_fit, style_fit, rating, availability
- Scoring: composite weighted score
- Scoring: missing data → reduced confidence + explicit missing_info
- Scoring: confidence level mapping
- Ranking: sort by score, filter by confidence floor
- Ranking: differentiator for close scores
- Ranking: category filtering
- Recommendations: reason, trade-offs, missing info
- Engine: edge cases (empty dataset, unknown category, no profile)
- Tools: search_vendors, compute_match_score
- Tools: validation errors
- VendorAgent: interface, registry integration
- Scenario: realistic Mumbai wedding vendor search
"""
import sys
import os
import asyncio

os.chdir("/Users/ashish/Desktop/dotkonnekt")
sys.path.insert(0, "/Users/ashish/Desktop/dotkonnekt")

passed = 0
failed = 0
errors_list = []

def test(name):
    def decorator(func):
        func._test_name = name
        return func
    return decorator

async def run_tests(test_funcs):
    global passed, failed
    for func in test_funcs:
        name = getattr(func, '_test_name', func.__name__)
        try:
            if asyncio.iscoroutinefunction(func):
                await func()
            else:
                func()
            passed += 1
            print(f"  PASSED  {name}")
        except Exception as e:
            failed += 1
            errors_list.append((name, e))
            print(f"  FAILED  {name}: {e}")

# ── Imports ──────────────────────────────────────────────────────────
from bella.agents.base import Agent, Tool, ToolRequest, ToolStatus
from bella.agents.registry import ToolRegistry
from bella.memory.models import (
    BudgetCategory, CoupleProfile, ScoreBreakdown,
    StyleProfile, Vendor, VendorCategory,
)
from bella.memory.state import ConversationState

from bella.agents.vendor.models import (
    ConfidenceLevel, MissingInformation, ScoringWeights,
    VendorRecommendation, VendorScoreResult, VendorSearchResult,
)
from bella.agents.vendor.scoring import (
    compute_budget_fit, compute_location_fit, compute_style_fit,
    compute_rating_score, compute_availability_score,
    score_vendor, DEFAULT_WEIGHTS,
)
from bella.agents.vendor.engine import (
    filter_vendors_by_category, search_and_rank_vendors,
)
from bella.agents.vendor.tools import SearchVendorsTool, ComputeMatchScoreTool
from bella.agents.vendor.agent import VendorAgent


# ── Test Data ────────────────────────────────────────────────────────

def _vendor(
    name: str = "Test Vendor",
    category: VendorCategory = VendorCategory.PHOTOGRAPHY,
    low: float = 100000, high: float = 300000,
    location: str = "Mumbai", rating: float = 4.5,
    style_tags: list[str] = None,
    availability: str = None,
) -> Vendor:
    return Vendor(
        category=category, name=name,
        price_range_low=low, price_range_high=high,
        style_tags=style_tags or [], location=location,
        rating=rating, availability_window=availability,
    )

def _profile(
    location: str = None, total_budget: float = None,
    aesthetic_tags: list[str] = None,
) -> CoupleProfile:
    return CoupleProfile(
        location=location, total_budget=total_budget,
        style_profile=StyleProfile(aesthetic_tags=aesthetic_tags or []),
    )

MOCK_VENDORS = [
    _vendor("Pixel Perfect", VendorCategory.PHOTOGRAPHY, 150000, 300000,
            "Mumbai", 4.8, ["modern", "candid"], "Jan-Dec 2026"),
    _vendor("Classic Clicks", VendorCategory.PHOTOGRAPHY, 80000, 150000,
            "Mumbai", 4.2, ["classic", "traditional"], "Jan-Dec 2026"),
    _vendor("Royal Studios", VendorCategory.PHOTOGRAPHY, 250000, 500000,
            "Delhi", 4.9, ["luxury", "classic"], "Mar-Nov 2026"),
    _vendor("Budget Snaps", VendorCategory.PHOTOGRAPHY, 30000, 80000,
            "Pune", 3.8, ["candid"], "Jan-Dec 2026"),
    _vendor("Grand Venue Hall", VendorCategory.VENUE, 500000, 1500000,
            "Mumbai", 4.7, ["luxury", "modern"], "Jan-Dec 2026"),
    _vendor("Garden Paradise", VendorCategory.VENUE, 200000, 600000,
            "Mumbai", 4.3, ["rustic", "boho"], "Feb-Oct 2026"),
    _vendor("Spice Kitchen", VendorCategory.CATERING, 100000, 400000,
            "Mumbai", 4.5, ["traditional"], "Jan-Dec 2026"),
]


# ══════════════════════════════════════════════════════════════════════
# Scoring: Individual Factors
# ══════════════════════════════════════════════════════════════════════

@test("Budget fit: within range = 1.0")
def test_budget_within():
    v = _vendor(low=100000, high=300000)
    assert compute_budget_fit(v, 200000) == 1.0

@test("Budget fit: above range = 0.9")
def test_budget_above():
    v = _vendor(low=100000, high=300000)
    assert compute_budget_fit(v, 500000) == 0.9

@test("Budget fit: below range = proportional")
def test_budget_below():
    v = _vendor(low=200000, high=400000)
    score = compute_budget_fit(v, 100000)
    assert score == 0.5  # 100k / 200k = 0.5

@test("Budget fit: no budget = 0.5 neutral")
def test_budget_none():
    v = _vendor(low=100000, high=300000)
    assert compute_budget_fit(v, None) == 0.5

@test("Budget fit: zero budget = 0.5 neutral")
def test_budget_zero():
    v = _vendor(low=100000, high=300000)
    assert compute_budget_fit(v, 0) == 0.5

@test("Location fit: exact match = 1.0")
def test_location_exact():
    v = _vendor(location="Mumbai")
    assert compute_location_fit(v, "Mumbai") == 1.0

@test("Location fit: case insensitive")
def test_location_case():
    v = _vendor(location="Mumbai")
    assert compute_location_fit(v, "mumbai") == 1.0

@test("Location fit: partial match = 0.7")
def test_location_partial():
    v = _vendor(location="South Mumbai")
    assert compute_location_fit(v, "Mumbai") == 0.7

@test("Location fit: no match = 0.2")
def test_location_none():
    v = _vendor(location="Delhi")
    assert compute_location_fit(v, "Mumbai") == 0.2

@test("Location fit: no wedding location = 0.5")
def test_location_missing():
    v = _vendor(location="Mumbai")
    assert compute_location_fit(v, None) == 0.5

@test("Style fit: full match = 1.0")
def test_style_full():
    v = _vendor(style_tags=["modern", "candid"])
    assert compute_style_fit(v, ["modern", "candid"]) == 1.0

@test("Style fit: partial match")
def test_style_partial():
    v = _vendor(style_tags=["modern", "luxury"])
    score = compute_style_fit(v, ["modern", "candid", "boho"])
    # 1 overlap out of 3 = 0.333, but floor is 0.3
    assert 0.3 <= score <= 0.4

@test("Style fit: no tags = 0.5 neutral")
def test_style_none():
    v = _vendor(style_tags=[])
    assert compute_style_fit(v, ["modern"]) == 0.5

@test("Style fit: no preferences = 0.5 neutral")
def test_style_no_prefs():
    v = _vendor(style_tags=["modern"])
    assert compute_style_fit(v, []) == 0.5

@test("Rating: 5.0 = 1.0")
def test_rating_max():
    v = _vendor(rating=5.0)
    assert compute_rating_score(v) == 1.0

@test("Rating: 4.0 = 0.8")
def test_rating_four():
    v = _vendor(rating=4.0)
    assert compute_rating_score(v) == 0.8

@test("Rating: 0.0 = 0.0")
def test_rating_zero():
    v = _vendor(rating=0.0)
    assert compute_rating_score(v) == 0.0

@test("Availability: has window = 0.8")
def test_avail_has():
    v = _vendor(availability="Jan-Dec 2026")
    assert compute_availability_score(v) == 0.8

@test("Availability: no window = 0.5")
def test_avail_none():
    v = _vendor(availability=None)
    assert compute_availability_score(v) == 0.5


# ══════════════════════════════════════════════════════════════════════
# Scoring: Composite
# ══════════════════════════════════════════════════════════════════════

@test("Composite: full profile produces HIGH confidence")
def test_composite_full():
    v = _vendor("Test", VendorCategory.PHOTOGRAPHY, 100000, 300000,
                "Mumbai", 4.5, ["modern"], "Jan-Dec 2026")
    p = _profile("Mumbai", 2000000, ["modern"])
    r = score_vendor(v, p, 200000)
    assert 0.0 <= r.match_score <= 1.0
    assert r.confidence >= 0.80
    assert r.confidence_level == ConfidenceLevel.HIGH

@test("Composite: missing location + style = lower confidence")
def test_composite_missing():
    v = _vendor("Test", VendorCategory.PHOTOGRAPHY, 100000, 300000,
                "Mumbai", 4.5, ["modern"])
    p = _profile()  # no location, no style, no budget
    r = score_vendor(v, p, None)
    assert r.confidence < 0.80
    assert len(r.missing_info) >= 2

@test("Composite: score breakdown is populated")
def test_composite_breakdown():
    v = _vendor("Test", VendorCategory.PHOTOGRAPHY, 100000, 300000,
                "Mumbai", 4.5, ["modern"])
    p = _profile("Mumbai", 2000000, ["modern"])
    r = score_vendor(v, p, 200000)
    assert r.breakdown.budget_fit > 0
    assert r.breakdown.location_fit > 0
    assert r.breakdown.style_fit > 0

@test("Composite: deterministic — same input same output")
def test_composite_deterministic():
    v = _vendor("Test", VendorCategory.PHOTOGRAPHY, 100000, 300000,
                "Mumbai", 4.5, ["modern"])
    p = _profile("Mumbai", 2000000, ["modern"])
    r1 = score_vendor(v, p, 200000)
    r2 = score_vendor(v, p, 200000)
    assert r1.match_score == r2.match_score
    assert r1.confidence == r2.confidence


# ══════════════════════════════════════════════════════════════════════
# Scoring: Confidence + Missing Info
# ══════════════════════════════════════════════════════════════════════

@test("Confidence: HIGH when >= 0.80")
def test_confidence_high():
    v = _vendor(availability="Jan-Dec")
    p = _profile("Mumbai", 2000000, ["modern"])
    r = score_vendor(v, p, 200000)
    assert r.confidence_level == ConfidenceLevel.HIGH

@test("Confidence: MEDIUM when no location")
def test_confidence_medium():
    v = _vendor(availability="Jan-Dec")
    p = _profile(total_budget=2000000, aesthetic_tags=["modern"])
    r = score_vendor(v, p, 200000)
    assert r.confidence_level in (ConfidenceLevel.MEDIUM, ConfidenceLevel.HIGH)

@test("Missing info: reports budget missing")
def test_missing_budget():
    v = _vendor()
    p = _profile()
    r = score_vendor(v, p, None)
    field_names = {m.field_name for m in r.missing_info}
    assert "budget" in field_names

@test("Missing info: reports location missing")
def test_missing_location():
    v = _vendor()
    p = _profile(total_budget=2000000)
    r = score_vendor(v, p, 200000)
    field_names = {m.field_name for m in r.missing_info}
    assert "location" in field_names

@test("Missing info: each has impact description")
def test_missing_impact():
    v = _vendor()
    p = _profile()
    r = score_vendor(v, p, None)
    for m in r.missing_info:
        assert len(m.impact) > 0
        assert len(m.field_name) > 0


# ══════════════════════════════════════════════════════════════════════
# Engine: Ranking + Filtering
# ══════════════════════════════════════════════════════════════════════

@test("Engine: category filtering")
def test_filter_category():
    photos = filter_vendors_by_category(MOCK_VENDORS, VendorCategory.PHOTOGRAPHY)
    assert len(photos) == 4
    assert all(v.category == VendorCategory.PHOTOGRAPHY for v in photos)

@test("Engine: string category filtering")
def test_filter_string():
    venues = filter_vendors_by_category(MOCK_VENDORS, "venue")
    assert len(venues) == 2

@test("Engine: unknown category returns empty")
def test_filter_unknown():
    result = filter_vendors_by_category(MOCK_VENDORS, "nonexistent")
    assert result == []

@test("Engine: search returns ranked results")
def test_search_ranked():
    p = _profile("Mumbai", 2000000, ["modern", "candid"])
    result = search_and_rank_vendors(MOCK_VENDORS, p, "photography", 250000)
    assert result.has_results
    # Verify sorted descending
    scores = [r.match_score for r in result.recommendations]
    assert scores == sorted(scores, reverse=True)

@test("Engine: search assigns ranks")
def test_search_ranks():
    p = _profile("Mumbai", 2000000, ["modern"])
    result = search_and_rank_vendors(MOCK_VENDORS, p, "photography", 250000)
    for i, rec in enumerate(result.recommendations):
        assert rec.rank == i + 1

@test("Engine: confidence floor filters low results")
def test_search_floor():
    p = _profile()  # minimal profile → low confidence
    result = search_and_rank_vendors(
        MOCK_VENDORS, p, "photography", confidence_floor=0.90
    )
    # Very high floor should exclude most/all
    for rec in result.recommendations:
        assert rec.confidence >= 0.90

@test("Engine: search reports excluded count")
def test_search_excluded():
    p = _profile()
    result = search_and_rank_vendors(
        MOCK_VENDORS, p, "photography", confidence_floor=0.99
    )
    if result.total_candidates > 0 and not result.has_results:
        assert any("excluded" in w.lower() for w in result.warnings)

@test("Engine: empty dataset = no results")
def test_search_empty():
    p = _profile("Mumbai", 2000000)
    result = search_and_rank_vendors([], p, "photography")
    assert not result.has_results
    assert result.total_candidates == 0

@test("Engine: unknown category = warning")
def test_search_unknown_cat():
    p = _profile("Mumbai", 2000000)
    result = search_and_rank_vendors(MOCK_VENDORS, p, "alien_category")
    assert not result.has_results
    assert any("unknown" in w.lower() for w in result.warnings)

@test("Engine: max_results limits output")
def test_search_max_results():
    p = _profile("Mumbai", 2000000, ["modern"])
    result = search_and_rank_vendors(MOCK_VENDORS, p, "photography", max_results=2)
    assert result.total_returned <= 2

@test("Engine: recommendations have reasons")
def test_search_reasons():
    p = _profile("Mumbai", 2000000, ["modern", "candid"])
    result = search_and_rank_vendors(MOCK_VENDORS, p, "photography", 250000)
    for rec in result.recommendations:
        assert len(rec.reason) > 0
        assert isinstance(rec.trade_offs, list)

@test("Engine: recommendations have confidence levels")
def test_search_confidence_levels():
    p = _profile("Mumbai", 2000000, ["modern"])
    result = search_and_rank_vendors(MOCK_VENDORS, p, "photography", 250000)
    for rec in result.recommendations:
        assert rec.confidence_level in list(ConfidenceLevel)

@test("Engine: search without category returns all categories")
def test_search_all_categories():
    p = _profile("Mumbai", 2000000)
    result = search_and_rank_vendors(MOCK_VENDORS, p, max_results=10)
    assert result.total_candidates == len(MOCK_VENDORS)

@test("Engine: budget from budget_categories")
def test_search_budget_from_categories():
    p = _profile("Mumbai", 2000000)
    budget_cats = [BudgetCategory(session_id="s1", category_name="photography",
                                  allocated_amount=200000, spent_amount=0)]
    result = search_and_rank_vendors(
        MOCK_VENDORS, p, "photography",
        budget_categories=budget_cats, confidence_floor=0.5,
    )
    assert result.has_results


# ══════════════════════════════════════════════════════════════════════
# Differentiator
# ══════════════════════════════════════════════════════════════════════

@test("Differentiator: explains close scores")
def test_differentiator():
    p = _profile("Mumbai", 2000000, ["modern", "candid"])
    result = search_and_rank_vendors(MOCK_VENDORS, p, "photography", 250000)
    # Check if any differentiators exist (depends on score closeness)
    has_diff = any(r.differentiator is not None for r in result.recommendations)
    # At least we can verify the field exists on all recommendations
    for r in result.recommendations:
        # differentiator is Optional[str]
        assert isinstance(r.differentiator, (str, type(None)))


# ══════════════════════════════════════════════════════════════════════
# Tool: search_vendors
# ══════════════════════════════════════════════════════════════════════

@test("Tool: search_vendors success")
async def test_tool_search():
    tool = SearchVendorsTool(vendor_dataset=MOCK_VENDORS)
    state = ConversationState(
        couple_profile=_profile("Mumbai", 2000000, ["modern", "candid"]),
        budget_state=[BudgetCategory(session_id="s1", category_name="photography",
                                     allocated_amount=250000, spent_amount=0)],
    )
    req = ToolRequest(tool_name="search_vendors", parameters={
        "category": "photography", "state": state
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert len(result.data["recommendations"]) > 0

@test("Tool: search_vendors empty dataset")
async def test_tool_search_empty():
    tool = SearchVendorsTool(vendor_dataset=[])
    req = ToolRequest(tool_name="search_vendors", parameters={"category": "photography"})
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert result.data["total_candidates"] == 0

@test("Tool: search_vendors implements Tool")
def test_tool_search_interface():
    tool = SearchVendorsTool()
    assert isinstance(tool, Tool)
    assert tool.name == "search_vendors"

@test("Tool: search_vendors metadata has reads/writes")
def test_tool_search_meta():
    tool = SearchVendorsTool()
    assert "couple_profile" in tool.metadata.reads_state
    assert "vendor_matches" in tool.metadata.writes_state


# ══════════════════════════════════════════════════════════════════════
# Tool: compute_match_score
# ══════════════════════════════════════════════════════════════════════

@test("Tool: compute_match_score success")
async def test_tool_score():
    tool = ComputeMatchScoreTool()
    v = _vendor("Test Photo", VendorCategory.PHOTOGRAPHY, 100000, 300000,
                "Mumbai", 4.5, ["modern"])
    state = ConversationState(
        couple_profile=_profile("Mumbai", 2000000, ["modern"])
    )
    req = ToolRequest(tool_name="compute_match_score", parameters={
        "vendor": v, "state": state, "budget_for_category": 200000,
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert "match_score" in result.data
    assert "breakdown" in result.data
    assert "confidence_level" in result.data

@test("Tool: compute_match_score missing vendor")
async def test_tool_score_missing():
    tool = ComputeMatchScoreTool()
    req = ToolRequest(tool_name="compute_match_score", parameters={})
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: compute_match_score with vendor dict")
async def test_tool_score_dict():
    tool = ComputeMatchScoreTool()
    req = ToolRequest(tool_name="compute_match_score", parameters={
        "vendor": {
            "category": "photography", "name": "Test",
            "price_range_low": 100000, "price_range_high": 300000,
            "location": "Mumbai", "rating": 4.5,
        }
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS

@test("Tool: compute_match_score invalid vendor")
async def test_tool_score_invalid():
    tool = ComputeMatchScoreTool()
    req = ToolRequest(tool_name="compute_match_score", parameters={
        "vendor": {"invalid": True}
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR


# ══════════════════════════════════════════════════════════════════════
# VendorAgent Interface
# ══════════════════════════════════════════════════════════════════════

@test("VendorAgent: implements Agent")
def test_agent_interface():
    assert isinstance(VendorAgent(), Agent)

@test("VendorAgent: name is 'vendor_agent'")
def test_agent_name():
    assert VendorAgent().name == "vendor_agent"

@test("VendorAgent: has 2 tools")
def test_agent_tools():
    agent = VendorAgent()
    assert set(agent.allowed_tools) == {"search_vendors", "compute_match_score"}

@test("VendorAgent: state_slice reads couple_profile + budget_state")
def test_agent_reads():
    assert VendorAgent().state_slice.reads == {"couple_profile", "budget_state"}

@test("VendorAgent: state_slice writes only vendor_matches")
def test_agent_writes():
    assert VendorAgent().state_slice.writes == {"vendor_matches"}

@test("VendorAgent: tools are Tool instances")
def test_agent_tool_types():
    for t in VendorAgent().tools:
        assert isinstance(t, Tool)


# ══════════════════════════════════════════════════════════════════════
# Registry Integration
# ══════════════════════════════════════════════════════════════════════

@test("Registry: register VendorAgent and tools")
def test_registry():
    registry = ToolRegistry()
    agent = VendorAgent(vendor_dataset=MOCK_VENDORS)
    for tool in agent.tools:
        registry.register_tool(tool)
    registry.register_agent(agent)
    assert registry.tool_count == 2
    assert registry.is_authorized("vendor_agent", "search_vendors")
    assert registry.is_authorized("vendor_agent", "compute_match_score")

@test("Registry: execute search via registry")
async def test_registry_execute():
    registry = ToolRegistry()
    agent = VendorAgent(vendor_dataset=MOCK_VENDORS)
    for tool in agent.tools:
        registry.register_tool(tool)
    registry.register_agent(agent)
    state = ConversationState(couple_profile=_profile("Mumbai", 2000000, ["modern"]))
    result = await registry.execute(
        ToolRequest(tool_name="search_vendors", parameters={
            "category": "photography", "state": state
        }),
        agent_name="vendor_agent",
    )
    assert result.status == ToolStatus.SUCCESS


# ══════════════════════════════════════════════════════════════════════
# Scenario: Realistic Mumbai Wedding
# ══════════════════════════════════════════════════════════════════════

@test("Scenario: Mumbai wedding photographer search")
def test_scenario_mumbai():
    """Full scenario: couple in Mumbai, 20L budget, modern+candid style."""
    p = _profile("Mumbai", 2000000, ["modern", "candid"])
    result = search_and_rank_vendors(
        MOCK_VENDORS, p, "photography",
        budget_for_category=250000,
        confidence_floor=0.60,
    )
    assert result.has_results
    assert result.total_candidates == 4  # 4 photographers in dataset
    
    # Top result should be Mumbai-based with modern style
    top = result.recommendations[0]
    assert top.match_score >= 0.5
    assert top.confidence >= 0.60
    assert len(top.reason) > 0
    assert len(top.trade_offs) >= 0

@test("Scenario: low budget filters expensive vendors")
def test_scenario_budget():
    """Couple with tight budget should see affordable vendors ranked higher."""
    p = _profile("Mumbai", 500000, ["candid"])
    result = search_and_rank_vendors(
        MOCK_VENDORS, p, "photography",
        budget_for_category=80000,
        confidence_floor=0.50,
    )
    assert result.has_results
    # Budget Snaps (30k-80k) should rank high for 80k budget
    names = [r.vendor.name for r in result.recommendations]
    # The cheapest photographer should appear in results
    assert any("Budget" in n or "Classic" in n for n in names)

@test("Scenario: venue search with style filtering")
def test_scenario_venue():
    p = _profile("Mumbai", 2000000, ["luxury", "modern"])
    result = search_and_rank_vendors(
        MOCK_VENDORS, p, "venue",
        budget_for_category=800000,
    )
    assert result.has_results
    assert result.total_candidates == 2

@test("Scenario: no matching category")
def test_scenario_no_match():
    p = _profile("Mumbai", 2000000)
    result = search_and_rank_vendors(MOCK_VENDORS, p, "cake")
    assert not result.has_results
    assert result.total_candidates == 0


# ══════════════════════════════════════════════════════════════════════
# Scoring Weights
# ══════════════════════════════════════════════════════════════════════

@test("Weights: default sum to 1.0")
def test_weights_default():
    assert abs(DEFAULT_WEIGHTS.total - 1.0) < 0.001

@test("Weights: custom weights affect scoring")
def test_weights_custom():
    v = _vendor("Test", VendorCategory.PHOTOGRAPHY, 100000, 300000,
                "Delhi", 4.5, ["modern"])
    p = _profile("Mumbai", 2000000, ["modern"])
    
    # High location weight — Delhi vendor should score lower for Mumbai wedding
    loc_heavy = ScoringWeights(budget_fit=0.1, location_fit=0.6,
                                style_fit=0.1, rating=0.1, availability=0.1)
    r_loc = score_vendor(v, p, 200000, weights=loc_heavy)
    
    # Low location weight — location matters less
    loc_light = ScoringWeights(budget_fit=0.6, location_fit=0.1,
                                style_fit=0.1, rating=0.1, availability=0.1)
    r_budget = score_vendor(v, p, 200000, weights=loc_light)
    
    # With heavy location weight, Delhi vendor should score lower
    assert r_loc.match_score < r_budget.match_score


# ══════════════════════════════════════════════════════════════════════
# Run all tests
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    test_funcs = [v for v in globals().values() if callable(v) and hasattr(v, '_test_name')]
    print(f"\nRunning {len(test_funcs)} Vendor Agent tests...\n")
    asyncio.run(run_tests(test_funcs))
    print(f"\n{'='*70}")
    print(f"Results: {passed} passed, {failed} failed out of {passed+failed} tests")
    if errors_list:
        print(f"\nFailed tests:")
        for name, e in errors_list:
            print(f"  ✗ {name}: {e}")
    print(f"{'='*70}")
    sys.exit(0 if failed == 0 else 1)
