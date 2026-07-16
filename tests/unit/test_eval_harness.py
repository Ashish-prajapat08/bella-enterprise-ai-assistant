"""Unit tests for the Evaluation Harness (§37)."""
import os
import sys
import asyncio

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

from bella.container import Container
from bella.memory.models import ConversationTurn, PromptVersion, PromptVersionStatus
from bella.eval.harness import EvaluationHarness


@test("Evaluation Harness: Evaluate conversation deterministic + LLM judge")
def test_evaluate_conversation():
    container = Container.for_testing()
    harness = container.eval_harness
    
    transcript = [
        ConversationTurn(session_id="1", speaker="user", content="I need a venue."),
        ConversationTurn(session_id="1", speaker="system", content="I can help with that.")
    ]
    
    # FakeLLMGateway generates "Fake response for..." which doesn't parse to 3 floats.
    # The harness should fallback to defaults (0.5).
    # Deterministic checks give completeness 1.0, policy 1.0
    
    async def _run():
        run_record = await harness.evaluate_conversation(transcript)
        assert run_record.golden_set_version == "live_conversation"
        assert run_record.score_breakdown["tone"] == 0.5
        assert run_record.score_breakdown["completeness"] == 1.0
        assert "composite" in run_record.score_breakdown
        
    asyncio.run(_run())


@test("Evaluation Harness: Completeness penalty on failure strings")
def test_evaluate_conversation_penalty():
    container = Container.for_testing()
    harness = container.eval_harness
    
    transcript = [
        ConversationTurn(session_id="1", speaker="user", content="I need a venue."),
        ConversationTurn(session_id="1", speaker="system", content="I'm not sure how to help with that.")
    ]
    
    async def _run():
        run_record = await harness.evaluate_conversation(transcript)
        assert run_record.score_breakdown["completeness"] == 0.9 # Penalized by 0.1
        
    asyncio.run(_run())


@test("Evaluation Harness: Evaluate Prompt Revision (Promotion via Decision Engine)")
def test_evaluate_prompt_revision_promotion():
    container = Container.for_testing()
    harness = container.eval_harness
    
    # We mock out the decision engine's gate behavior for a clean test
    container.decision_engine.evaluate_prompt_promotion = lambda new, curr: new > curr
    
    proposed = PromptVersion(
        agent_owner="budget_agent",
        version_number=2,
        content_ref="file:///tmp/budget_agent_v2.txt",
        rationale="Fixes hallucination issue.",
        status=PromptVersionStatus.PROPOSED
    )
    
    # Golden dataset (2 mock conversations)
    golden = [
        [ConversationTurn(session_id="g1", speaker="user", content="test")],
        [ConversationTurn(session_id="g2", speaker="user", content="test 2")]
    ]
    
    async def _run():
        # Baseline score = 0.5. Since the fallback mock produces 0.5 for everything, 
        # the composite will be ~0.7.
        # So 0.7 > 0.5 should pass.
        run_record = await harness.evaluate_prompt_revision(proposed, current_score=0.5, golden_dataset=golden)
        assert run_record.prompt_version_id == proposed.id
        assert run_record.passed_gate is True
        
        # If baseline is 0.9, it should fail
        run_record_fail = await harness.evaluate_prompt_revision(proposed, current_score=0.9, golden_dataset=golden)
        assert run_record_fail.passed_gate is False

    asyncio.run(_run())


if __name__ == "__main__":
    print("\nRunning Evaluation Harness Tests...\n")
    run_tests()
    print(f"\n{'='*70}")
    print(f"Results: {passed} passed, {failed} failed out of {passed+failed} tests")
    if errors:
        print(f"\nFailed tests:")
        for name, e in errors:
            print(f"  ✗ {name}:\n{e}")
    print(f"{'='*70}")
    sys.exit(0 if failed == 0 else 1)
