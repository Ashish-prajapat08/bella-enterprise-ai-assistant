import pytest
from bella.orchestration.parameter_mapper import _normalize_currency, ParameterMapper
from bella.memory.state import ConversationState

def test_normalize_currency():
    # Test valid Indian currency strings
    assert _normalize_currency("₹5 lakh") == 500000.0
    assert _normalize_currency("5 lakh") == 500000.0
    assert _normalize_currency("20 lakh") == 2000000.0
    assert _normalize_currency("2 crore") == 20000000.0
    assert _normalize_currency("₹50,000") == 50000.0
    
    # Test raw strings and numbers
    assert _normalize_currency("500000") == 500000.0
    assert _normalize_currency("500000.50") == 500000.50
    assert _normalize_currency("1000") == 1000.0
    
    # Test already normalized
    assert _normalize_currency(1000) == 1000.0
    assert _normalize_currency(1000.5) == 1000.5
    
    # Test invalid values (should return original)
    assert _normalize_currency("unparseable") == "unparseable"
    assert _normalize_currency(None) is None

def test_parameter_mapper_normalizes_budget_keys():
    mapper = ParameterMapper()
    state = ConversationState(session_id="test")
    
    # Tool: update_budget_category (budget_amount -> allocated_amount)
    planner_params = {
        "budget_amount": "₹5 lakh",
        "category": "catering"
    }
    
    mapped = mapper.map(
        agent_name="budget_agent",
        tool_name="update_budget_category",
        planner_params=planner_params,
        state=state
    )
    
    assert mapped["allocated_amount"] == 500000.0
    assert mapped["category_name"] == "catering"

    # Tool: recommend_allocations (budget_amount -> total_budget)
    mapped = mapper.map(
        agent_name="budget_agent",
        tool_name="recommend_allocations",
        planner_params=planner_params,
        state=state
    )
    
    assert mapped["total_budget"] == 500000.0
    
    # Ensure non-budget fields aren't normalized even if they have numeric names
    # Note: the test doesn't check non-budget fields thoroughly yet, but checks the pass-through logic
