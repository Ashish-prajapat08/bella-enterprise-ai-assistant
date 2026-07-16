"""Unit tests for the Decision Engine (§52)."""
import os
import sys

# Ensure dotkonnekt is in sys.path
os.chdir("/Users/ashish/Desktop/dotkonnekt")
sys.path.insert(0, "/Users/ashish/Desktop/dotkonnekt")

def test(name):
    def decorator(func):
        func._test_name = name
        return func
    return decorator


passed = 0
failed = 0
errors = []

def run_tests():
    global passed, failed
    test_funcs = [v for k, v in globals().items() if callable(v) and hasattr(v, '_test_name')]
    for func in test_funcs:
        name = getattr(func, '_test_name')
        try:
            func()
            passed += 1
            print(f"  PASSED  {name}")
        except Exception as e:
            failed += 1
            import traceback
            tb = traceback.format_exc()
            errors.append((name, f"{e}\n{tb}"))
            print(f"  FAILED  {name}: {e}")

from bella.config import BellaConfig
from bella.governance.decision_engine import DecisionEngine

# Setup fake config for tests
fake_config = BellaConfig(
    llm_provider="openai",
    llm_model="fake-model",
    db_url="sqlite:///:memory:",
    vector_store_path="",
    eval_threshold=0.80,
    log_level="INFO",
    enable_reflection=True,
    session_idle_timeout_min=30,
)

engine = DecisionEngine(fake_config)


@test("Budget Allocation: Under budget")
def test_budget_under():
    res = engine.evaluate_budget_allocation(allocated=4000, total=5000)
    assert res.is_approved
    assert not res.is_overallocated
    assert res.allocated_amount == 4000
    assert res.total_budget == 5000


@test("Budget Allocation: Over budget")
def test_budget_over():
    res = engine.evaluate_budget_allocation(allocated=6000, total=5000)
    assert not res.is_approved
    assert res.is_overallocated


@test("Budget Allocation: Exact match")
def test_budget_exact():
    res = engine.evaluate_budget_allocation(allocated=5000, total=5000)
    assert res.is_approved
    assert not res.is_overallocated


@test("Vendor Confidence: Below floor")
def test_vendor_below_floor():
    res = engine.evaluate_vendor_confidence(score=0.59)
    assert not res.is_approved
    assert res.score == 0.59
    assert res.floor_required == 0.60


@test("Vendor Confidence: Meets floor")
def test_vendor_meets_floor():
    res = engine.evaluate_vendor_confidence(score=0.60)
    assert res.is_approved


@test("Vendor Confidence: Exceeds floor")
def test_vendor_exceeds_floor():
    res = engine.evaluate_vendor_confidence(score=0.85)
    assert res.is_approved


@test("Eval Promotion: Strictly better and meets threshold")
def test_eval_better_meets_threshold():
    res = engine.evaluate_prompt_promotion(new_score=0.85, current_score=0.80)
    assert res.is_approved


@test("Eval Promotion: Better but fails threshold")
def test_eval_better_fails_threshold():
    res = engine.evaluate_prompt_promotion(new_score=0.75, current_score=0.70)
    assert not res.is_approved
    assert "fails to meet global minimum" in res.reason


@test("Eval Promotion: Worse than current")
def test_eval_worse():
    res = engine.evaluate_prompt_promotion(new_score=0.85, current_score=0.90)
    assert not res.is_approved
    assert "not strictly better" in res.reason


@test("Eval Promotion: Tie (Rejected to avoid churn)")
def test_eval_tie():
    res = engine.evaluate_prompt_promotion(new_score=0.85, current_score=0.85)
    assert not res.is_approved
    assert "not strictly better" in res.reason


if __name__ == "__main__":
    print("\nRunning Decision Engine Tests...\n")
    run_tests()
    print(f"\n{'='*70}")
    print(f"Results: {passed} passed, {failed} failed out of {passed+failed} tests")
    if errors:
        print(f"\nFailed tests:")
        for name, e in errors:
            print(f"  ✗ {name}:\n{e}")
    print(f"{'='*70}")
    sys.exit(0 if failed == 0 else 1)
