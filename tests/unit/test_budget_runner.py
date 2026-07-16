#!/usr/bin/env python3
"""Unit tests for the Budget Agent — Module 6 (§46, §58).

All tests are zero-network, deterministic.
Tests use direct function calls to engine.py and tool.execute().

Test coverage:
- Budget models (CategorySummary, BudgetSummary, AllocationRecommendation, etc.)
- Budget engine: summary computation
- Budget engine: overallocation check (BR-1)
- Budget engine: allocation recommendations
- Budget engine: savings opportunities
- Budget engine: edge cases (empty categories, no budget, zero budget)
- Health status determination
- Tool: get_budget_summary
- Tool: update_budget_category
- Tool: check_overallocation
- Tool: recommend_allocations
- Tool: find_savings
- Tool validation errors
- BudgetAgent interface
- BudgetAgent registration with ToolRegistry
"""
import sys
import os
import asyncio

os.chdir("/Users/ashish/Desktop/dotkonnekt")
sys.path.insert(0, "/Users/ashish/Desktop/dotkonnekt")

passed = 0
failed = 0
errors = []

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
            errors.append((name, e))
            print(f"  FAILED  {name}: {e}")

# ── Imports ──────────────────────────────────────────────────────────
from bella.agents.base import Agent, Tool, ToolRequest, ToolResult, ToolStatus
from bella.agents.registry import ToolRegistry
from bella.memory.models import BudgetCategory, CoupleProfile
from bella.memory.state import ConversationState

from bella.agents.budget.models import (
    AllocationRecommendation, BudgetHealthStatus, BudgetRecommendation,
    BudgetSummary, CategorySummary, OverallocationResult,
)
from bella.agents.budget.engine import (
    compute_budget_summary, check_overallocation,
    recommend_allocations, find_savings_opportunities,
    DEFAULT_ALLOCATION_PERCENTAGES,
)
from bella.agents.budget.tools import (
    GetBudgetSummaryTool, UpdateBudgetCategoryTool,
    CheckOverallocationTool, RecommendAllocationsTool,
    FindSavingsTool,
)
from bella.agents.budget.agent import BudgetAgent


# ── Helpers ──────────────────────────────────────────────────────────

def _cat(name: str, allocated: float, spent: float = 0.0, session_id: str = "s1") -> BudgetCategory:
    return BudgetCategory(session_id=session_id, category_name=name,
                          allocated_amount=allocated, spent_amount=spent)

def _state(cats: list[BudgetCategory] = None, total_budget: float = None) -> ConversationState:
    profile = CoupleProfile(total_budget=total_budget) if total_budget else CoupleProfile()
    return ConversationState(budget_state=cats or [], couple_profile=profile)


# ══════════════════════════════════════════════════════════════════════
# Budget Model Tests
# ══════════════════════════════════════════════════════════════════════

@test("Model: CategorySummary")
def test_cat_summary():
    cs = CategorySummary(category_name="venue", allocated_amount=500000, spent_amount=200000,
                         remaining_amount=300000, percentage_of_total=25.0, percentage_spent=40.0,
                         is_overspent=False)
    assert cs.remaining_amount == 300000
    assert not cs.is_overspent

@test("Model: BudgetHealthStatus all values")
def test_health_statuses():
    expected = {"healthy", "warning", "overallocated", "no_budget_set"}
    actual = {s.value for s in BudgetHealthStatus}
    assert actual == expected

@test("Model: AllocationRecommendation carries trade-offs")
def test_recommendation_model():
    r = AllocationRecommendation(
        category_name="photography", recommended_amount=240000,
        recommended_percentage=12.0, reason="Industry guideline",
        confidence=0.85, trade_offs=["Reducing budget limits photographer options."]
    )
    assert r.confidence == 0.85
    assert len(r.trade_offs) == 1

@test("Model: OverallocationResult")
def test_overallocation_model():
    r = OverallocationResult(is_overallocated=True, total_budget=2000000,
                             total_allocated=2500000, overallocation_amount=500000)
    assert r.is_overallocated
    assert r.overallocation_amount == 500000


# ══════════════════════════════════════════════════════════════════════
# Engine: Budget Summary
# ══════════════════════════════════════════════════════════════════════

@test("Engine: empty categories + no budget = NO_BUDGET_SET")
def test_summary_empty():
    s = compute_budget_summary([], None)
    assert s.health == BudgetHealthStatus.NO_BUDGET_SET
    assert s.total_allocated == 0.0
    assert s.category_count == 0

@test("Engine: categories + no budget = HEALTHY")
def test_summary_no_total():
    cats = [_cat("venue", 500000), _cat("photo", 200000)]
    s = compute_budget_summary(cats, None)
    assert s.health == BudgetHealthStatus.HEALTHY
    assert s.total_allocated == 700000
    assert s.total_spent == 0.0

@test("Engine: within budget = HEALTHY")
def test_summary_healthy():
    cats = [_cat("venue", 500000, 100000), _cat("photo", 200000, 50000)]
    s = compute_budget_summary(cats, 2000000)
    assert s.health == BudgetHealthStatus.HEALTHY
    assert s.total_allocated == 700000
    assert s.total_spent == 150000
    assert s.total_remaining == 2000000 - 150000
    assert s.unallocated == 2000000 - 700000

@test("Engine: overallocated = OVERALLOCATED")
def test_summary_overallocated():
    cats = [_cat("venue", 1500000), _cat("catering", 1000000)]
    s = compute_budget_summary(cats, 2000000)
    assert s.health == BudgetHealthStatus.OVERALLOCATED
    assert s.overallocation_amount == 500000

@test("Engine: overspent category = WARNING")
def test_summary_overspent():
    cats = [_cat("venue", 500000, 600000)]
    s = compute_budget_summary(cats, 2000000)
    assert s.health == BudgetHealthStatus.WARNING

@test("Engine: high spending (≥80%) = WARNING")
def test_summary_high_spending():
    cats = [_cat("venue", 500000, 410000)]  # 82% spent
    s = compute_budget_summary(cats, 2000000)
    assert s.health == BudgetHealthStatus.WARNING

@test("Engine: category percentages computed correctly")
def test_summary_percentages():
    cats = [_cat("venue", 500000, 100000)]
    s = compute_budget_summary(cats, 2000000)
    assert len(s.categories) == 1
    assert s.categories[0].percentage_of_total == 25.0
    assert s.categories[0].percentage_spent == 20.0
    assert not s.categories[0].is_overspent

@test("Engine: zero allocation has 0% spent")
def test_summary_zero_allocation():
    cats = [_cat("misc", 0.0)]
    s = compute_budget_summary(cats, 2000000)
    assert s.categories[0].percentage_spent == 0.0

@test("Engine: summary remaining with no total budget")
def test_summary_remaining_no_total():
    cats = [_cat("venue", 500000, 200000)]
    s = compute_budget_summary(cats, None)
    assert s.total_remaining == 300000  # allocated - spent
    assert s.unallocated == 0.0


# ══════════════════════════════════════════════════════════════════════
# Engine: Overallocation Check (BR-1)
# ══════════════════════════════════════════════════════════════════════

@test("Overallocation: within budget")
def test_overalloc_within():
    cats = [_cat("venue", 500000)]
    r = check_overallocation(cats, 2000000)
    assert not r.is_overallocated
    assert r.overallocation_amount == 0.0
    assert r.recommendation is None

@test("Overallocation: exceeds budget")
def test_overalloc_exceeds():
    cats = [_cat("venue", 1500000), _cat("catering", 1000000)]
    r = check_overallocation(cats, 2000000)
    assert r.is_overallocated
    assert r.overallocation_amount == 500000
    assert r.recommendation is not None

@test("Overallocation: no budget set")
def test_overalloc_no_budget():
    cats = [_cat("venue", 500000)]
    r = check_overallocation(cats, None)
    assert not r.is_overallocated
    assert r.recommendation is not None  # suggests setting a budget

@test("Overallocation: empty categories no budget")
def test_overalloc_empty():
    r = check_overallocation([], None)
    assert not r.is_overallocated
    assert r.recommendation is None

@test("Overallocation: detects overspent categories")
def test_overalloc_overspent_cats():
    cats = [_cat("venue", 500000, 600000)]
    r = check_overallocation(cats, 2000000)
    assert "venue" in r.overallocated_categories

@test("Overallocation: exact budget = not overallocated")
def test_overalloc_exact():
    cats = [_cat("venue", 1000000), _cat("catering", 1000000)]
    r = check_overallocation(cats, 2000000)
    assert not r.is_overallocated
    assert r.overallocation_amount == 0.0


# ══════════════════════════════════════════════════════════════════════
# Engine: Allocation Recommendations
# ══════════════════════════════════════════════════════════════════════

@test("Recommendations: default categories")
def test_recommend_default():
    r = recommend_allocations(2000000)
    assert len(r.allocations) == len(DEFAULT_ALLOCATION_PERCENTAGES)
    assert r.total_budget == 2000000
    assert r.total_recommended > 0

@test("Recommendations: specific categories")
def test_recommend_specific():
    r = recommend_allocations(2000000, requested_categories=["venue", "photography"])
    assert len(r.allocations) == 2
    names = {a.category_name for a in r.allocations}
    assert names == {"venue", "photography"}

@test("Recommendations: each has reason and confidence")
def test_recommend_has_reason():
    r = recommend_allocations(2000000, requested_categories=["venue"])
    assert len(r.allocations) == 1
    a = r.allocations[0]
    assert len(a.reason) > 0
    assert 0.0 <= a.confidence <= 1.0
    assert isinstance(a.trade_offs, list)

@test("Recommendations: with existing categories")
def test_recommend_with_existing():
    existing = [_cat("venue", 600000)]
    r = recommend_allocations(2000000, existing_categories=existing)
    # Should not recommend for venue since it's already allocated
    names = {a.category_name for a in r.allocations}
    assert "venue" not in names
    # Should warn about existing allocations
    assert any("existing" in w.lower() for w in r.warnings)

@test("Recommendations: total doesn't exceed budget")
def test_recommend_within_budget():
    r = recommend_allocations(2000000)
    assert r.total_recommended <= 2000000 + 1  # allow rounding

@test("Recommendations: unknown category gets lower confidence")
def test_recommend_unknown_cat():
    r = recommend_allocations(2000000, requested_categories=["custom_thing"])
    assert r.allocations[0].confidence == 0.60

@test("Recommendations: summary is non-empty")
def test_recommend_summary():
    r = recommend_allocations(2000000)
    assert len(r.summary) > 0


# ══════════════════════════════════════════════════════════════════════
# Engine: Savings Opportunities
# ══════════════════════════════════════════════════════════════════════

@test("Savings: overallocated category detected")
def test_savings_overallocated():
    # Venue at 50% is well above the 25% guideline
    cats = [_cat("venue", 1000000)]
    opps = find_savings_opportunities(cats, 2000000)
    assert len(opps) >= 1
    assert any("venue" in o.category_name.lower() for o in opps)

@test("Savings: normally allocated category not flagged")
def test_savings_normal():
    cats = [_cat("venue", 500000)]  # 25% of 2M = normal
    opps = find_savings_opportunities(cats, 2000000)
    # Should not flag venue as savings opportunity (25% matches guideline)
    venue_opps = [o for o in opps if "venue" in o.category_name.lower()
                  and "above" in o.reason.lower()]
    assert len(venue_opps) == 0

@test("Savings: empty categories = no opportunities")
def test_savings_empty():
    opps = find_savings_opportunities([], 2000000)
    assert len(opps) == 0

@test("Savings: no budget = no opportunities")
def test_savings_no_budget():
    cats = [_cat("venue", 500000)]
    opps = find_savings_opportunities(cats, None)
    assert len(opps) == 0

@test("Savings: unspent large allocation flagged")
def test_savings_unspent():
    cats = [_cat("venue", 300000, 0)]  # 15% but unspent and > 10%
    opps = find_savings_opportunities(cats, 2000000)
    # Should be flagged as underutilized
    assert any("nothing spent" in o.reason.lower() for o in opps)


# ══════════════════════════════════════════════════════════════════════
# Tool: get_budget_summary
# ══════════════════════════════════════════════════════════════════════

@test("Tool: get_budget_summary with state")
async def test_tool_summary():
    tool = GetBudgetSummaryTool()
    state = _state([_cat("venue", 500000, 100000)], 2000000)
    req = ToolRequest(tool_name="get_budget_summary", parameters={"state": state})
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert result.data["total_allocated"] == 500000
    assert result.data["health"] == "healthy"

@test("Tool: get_budget_summary missing state")
async def test_tool_summary_no_state():
    tool = GetBudgetSummaryTool()
    req = ToolRequest(tool_name="get_budget_summary", parameters={})
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: get_budget_summary implements Tool interface")
def test_tool_summary_interface():
    tool = GetBudgetSummaryTool()
    assert isinstance(tool, Tool)
    assert tool.name == "get_budget_summary"


# ══════════════════════════════════════════════════════════════════════
# Tool: update_budget_category
# ══════════════════════════════════════════════════════════════════════

@test("Tool: update_budget_category success")
async def test_tool_update():
    tool = UpdateBudgetCategoryTool()
    req = ToolRequest(tool_name="update_budget_category", parameters={
        "category_name": "photography", "allocated_amount": 240000, "session_id": "s1"
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert result.data["action"] == "upsert"
    assert result.data["category"]["category_name"] == "photography"
    assert result.data["category"]["allocated_amount"] == 240000

@test("Tool: update_budget_category missing name")
async def test_tool_update_no_name():
    tool = UpdateBudgetCategoryTool()
    req = ToolRequest(tool_name="update_budget_category", parameters={
        "allocated_amount": 240000, "session_id": "s1"
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: update_budget_category invalid amount")
async def test_tool_update_bad_amount():
    tool = UpdateBudgetCategoryTool()
    req = ToolRequest(tool_name="update_budget_category", parameters={
        "category_name": "photo", "allocated_amount": "abc", "session_id": "s1"
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: update_budget_category negative amount")
async def test_tool_update_negative():
    tool = UpdateBudgetCategoryTool()
    req = ToolRequest(tool_name="update_budget_category", parameters={
        "category_name": "photo", "allocated_amount": -100, "session_id": "s1"
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: update_budget_category missing session_id")
async def test_tool_update_no_session():
    tool = UpdateBudgetCategoryTool()
    req = ToolRequest(tool_name="update_budget_category", parameters={
        "category_name": "photo", "allocated_amount": 100000
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: update_budget_category with spent_amount")
async def test_tool_update_with_spent():
    tool = UpdateBudgetCategoryTool()
    req = ToolRequest(tool_name="update_budget_category", parameters={
        "category_name": "venue", "allocated_amount": 500000,
        "session_id": "s1", "spent_amount": 200000
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert result.data["category"]["spent_amount"] == 200000


# ══════════════════════════════════════════════════════════════════════
# Tool: check_overallocation
# ══════════════════════════════════════════════════════════════════════

@test("Tool: check_overallocation within budget")
async def test_tool_overalloc_ok():
    tool = CheckOverallocationTool()
    state = _state([_cat("venue", 500000)], 2000000)
    req = ToolRequest(tool_name="check_overallocation", parameters={"state": state})
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert result.data["is_overallocated"] is False

@test("Tool: check_overallocation exceeds budget")
async def test_tool_overalloc_over():
    tool = CheckOverallocationTool()
    state = _state([_cat("venue", 1500000), _cat("catering", 1000000)], 2000000)
    req = ToolRequest(tool_name="check_overallocation", parameters={"state": state})
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert result.data["is_overallocated"] is True
    assert result.data["overallocation_amount"] == 500000

@test("Tool: check_overallocation missing state")
async def test_tool_overalloc_no_state():
    tool = CheckOverallocationTool()
    req = ToolRequest(tool_name="check_overallocation", parameters={})
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR


# ══════════════════════════════════════════════════════════════════════
# Tool: recommend_allocations
# ══════════════════════════════════════════════════════════════════════

@test("Tool: recommend_allocations success")
async def test_tool_recommend():
    tool = RecommendAllocationsTool()
    req = ToolRequest(tool_name="recommend_allocations", parameters={"total_budget": 2000000})
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert len(result.data["allocations"]) > 0

@test("Tool: recommend_allocations invalid budget")
async def test_tool_recommend_bad():
    tool = RecommendAllocationsTool()
    req = ToolRequest(tool_name="recommend_allocations", parameters={"total_budget": "abc"})
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: recommend_allocations zero budget")
async def test_tool_recommend_zero():
    tool = RecommendAllocationsTool()
    req = ToolRequest(tool_name="recommend_allocations", parameters={"total_budget": 0})
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR

@test("Tool: recommend_allocations with specific categories")
async def test_tool_recommend_specific():
    tool = RecommendAllocationsTool()
    req = ToolRequest(tool_name="recommend_allocations", parameters={
        "total_budget": 2000000, "categories": ["venue", "photography"]
    })
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert len(result.data["allocations"]) == 2


# ══════════════════════════════════════════════════════════════════════
# Tool: find_savings
# ══════════════════════════════════════════════════════════════════════

@test("Tool: find_savings success")
async def test_tool_savings():
    tool = FindSavingsTool()
    state = _state([_cat("venue", 1000000)], 2000000)
    req = ToolRequest(tool_name="find_savings", parameters={"state": state})
    result = await tool.execute(req)
    assert result.status == ToolStatus.SUCCESS
    assert "opportunities" in result.data

@test("Tool: find_savings missing state")
async def test_tool_savings_no_state():
    tool = FindSavingsTool()
    req = ToolRequest(tool_name="find_savings", parameters={})
    result = await tool.execute(req)
    assert result.status == ToolStatus.VALIDATION_ERROR


# ══════════════════════════════════════════════════════════════════════
# BudgetAgent Interface
# ══════════════════════════════════════════════════════════════════════

@test("BudgetAgent: implements Agent")
def test_agent_interface():
    agent = BudgetAgent()
    assert isinstance(agent, Agent)

@test("BudgetAgent: name is 'budget_agent'")
def test_agent_name():
    assert BudgetAgent().name == "budget_agent"

@test("BudgetAgent: responsibility is non-empty")
def test_agent_resp():
    assert len(BudgetAgent().responsibility) > 0

@test("BudgetAgent: has 5 tools")
def test_agent_tools():
    agent = BudgetAgent()
    assert len(agent.allowed_tools) == 5
    expected = {"get_budget_summary", "update_budget_category",
                "check_overallocation", "recommend_allocations", "find_savings"}
    assert set(agent.allowed_tools) == expected

@test("BudgetAgent: state_slice reads budget_state and couple_profile")
def test_agent_reads():
    assert BudgetAgent().state_slice.reads == {"budget_state", "couple_profile"}

@test("BudgetAgent: state_slice writes only budget_state")
def test_agent_writes():
    assert BudgetAgent().state_slice.writes == {"budget_state"}

@test("BudgetAgent: tools are Tool instances")
def test_agent_tool_instances():
    agent = BudgetAgent()
    for t in agent.tools:
        assert isinstance(t, Tool)


# ══════════════════════════════════════════════════════════════════════
# BudgetAgent + ToolRegistry Integration
# ══════════════════════════════════════════════════════════════════════

@test("Registry: register BudgetAgent and all tools")
def test_registry_registration():
    registry = ToolRegistry()
    agent = BudgetAgent()
    for tool in agent.tools:
        registry.register_tool(tool)
    registry.register_agent(agent)
    assert registry.tool_count == 5
    assert registry.agent_count == 1

@test("Registry: BudgetAgent tools discoverable")
def test_registry_discovery():
    registry = ToolRegistry()
    agent = BudgetAgent()
    for tool in agent.tools:
        registry.register_tool(tool)
    registry.register_agent(agent)
    tools = registry.list_tools_for_agent("budget_agent")
    assert len(tools) == 5
    names = {t.name for t in tools}
    assert "get_budget_summary" in names

@test("Registry: BudgetAgent authorized for its tools")
def test_registry_authorized():
    registry = ToolRegistry()
    agent = BudgetAgent()
    for tool in agent.tools:
        registry.register_tool(tool)
    registry.register_agent(agent)
    assert registry.is_authorized("budget_agent", "get_budget_summary")
    assert registry.is_authorized("budget_agent", "update_budget_category")

@test("Registry: execute tool via registry")
async def test_registry_execute():
    registry = ToolRegistry()
    agent = BudgetAgent()
    for tool in agent.tools:
        registry.register_tool(tool)
    registry.register_agent(agent)
    state = _state([_cat("venue", 500000)], 2000000)
    result = await registry.execute(
        ToolRequest(tool_name="get_budget_summary", parameters={"state": state}),
        agent_name="budget_agent",
    )
    assert result.status == ToolStatus.SUCCESS


# ══════════════════════════════════════════════════════════════════════
# Multi-category Scenario
# ══════════════════════════════════════════════════════════════════════

@test("Scenario: full Indian wedding budget analysis")
def test_scenario_full():
    """Simulate a 20 lakh wedding budget with multiple categories."""
    total = 2000000  # 20 lakhs
    cats = [
        _cat("venue", 500000, 200000),       # 25%
        _cat("catering", 400000, 150000),     # 20%
        _cat("photography", 240000, 0),       # 12%
        _cat("decoration", 200000, 50000),    # 10%
        _cat("clothing", 200000, 100000),     # 10%
        _cat("entertainment", 100000, 0),     # 5%
        _cat("makeup", 100000, 30000),        # 5%
    ]
    s = compute_budget_summary(cats, total)
    assert s.health == BudgetHealthStatus.HEALTHY
    assert s.total_allocated == 1740000
    assert s.total_spent == 530000
    assert s.unallocated == 260000
    assert s.category_count == 7

    oa = check_overallocation(cats, total)
    assert not oa.is_overallocated

@test("Scenario: overallocated budget with recommendation")
def test_scenario_overallocated():
    total = 1500000  # 15 lakhs
    cats = [
        _cat("venue", 600000),
        _cat("catering", 500000),
        _cat("photography", 300000),
        _cat("decoration", 200000),
    ]
    s = compute_budget_summary(cats, total)
    assert s.health == BudgetHealthStatus.OVERALLOCATED
    assert s.overallocation_amount == 100000

    oa = check_overallocation(cats, total)
    assert oa.is_overallocated
    assert oa.overallocation_amount == 100000
    assert "exceed" in oa.recommendation.lower()


# ══════════════════════════════════════════════════════════════════════
# Run all tests
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    test_funcs = [v for v in globals().values() if callable(v) and hasattr(v, '_test_name')]
    print(f"\nRunning {len(test_funcs)} Budget Agent tests...\n")
    asyncio.run(run_tests(test_funcs))
    print(f"\n{'='*70}")
    print(f"Results: {passed} passed, {failed} failed out of {passed+failed} tests")
    if errors:
        print(f"\nFailed tests:")
        for name, e in errors:
            print(f"  ✗ {name}: {e}")
    print(f"{'='*70}")
    sys.exit(0 if failed == 0 else 1)
