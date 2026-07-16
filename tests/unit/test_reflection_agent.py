"""Unit tests for the Reflection Agent (§50)."""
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
from bella.agents.reflection.agent import (
    ReflectionAgent, CritiquePromptTool, ProposePromptRevisionTool, RequestEvalGateCheckTool
)


@test("Reflection Agent: Agent implements Agent interface correctly")
def test_reflection_agent_interface():
    agent = ReflectionAgent()
    assert agent.name == "reflection_agent"
    assert "load_transcript" in agent.allowed_tools
    assert "critique_prompt" in agent.allowed_tools
    
    # State slice reads/writes nothing from ConversationState directly
    assert len(agent.state_slice.reads) == 0
    assert len(agent.state_slice.writes) == 0


@test("Reflection Agent: Tool critique_prompt")
def test_tool_critique_prompt():
    tool = CritiquePromptTool()
    
    async def _run():
        res = await tool.execute(agent_name="budget_agent", transcript="user: budget 5k\nsystem: ok")
        assert res.status.name == "SUCCESS"
        assert "Critique for budget_agent" in res.data["critique"]
        
        # Missing fields
        res2 = await tool.execute(agent_name="budget_agent")
        assert res2.status.name == "ERROR"
        
    asyncio.run(_run())


@test("Reflection Agent: Tool propose_prompt_revision forces PROPOSED status")
def test_tool_propose_prompt_revision():
    tool = ProposePromptRevisionTool()
    
    async def _run():
        res = await tool.execute(
            agent_name="budget_agent", 
            new_prompt_text="Be more strict on budget", 
            rationale="Failed turn 3"
        )
        assert res.status.name == "SUCCESS"
        
        # Verify it defaults to PROPOSED and handles constraints
        assert res.data["agent_owner"] == "budget_agent"
        assert res.data["status"] == "proposed"  # PromptVersionStatus.PROPOSED
        assert res.data["rationale"] == "Failed turn 3"
        
    asyncio.run(_run())


@test("Reflection Agent: Tool request_eval_gate_check")
def test_tool_request_eval_gate():
    tool = RequestEvalGateCheckTool()
    
    async def _run():
        res = await tool.execute(prompt_version_id="pv_123")
        assert res.status.name == "SUCCESS"
        assert "pv_123" in res.data["status"]
        
    asyncio.run(_run())


if __name__ == "__main__":
    print("\nRunning Reflection Agent Tests...\n")
    run_tests()
    print(f"\n{'='*70}")
    print(f"Results: {passed} passed, {failed} failed out of {passed+failed} tests")
    if errors:
        print(f"\nFailed tests:")
        for name, e in errors:
            print(f"  ✗ {name}:\n{e}")
    print(f"{'='*70}")
    sys.exit(0 if failed == 0 else 1)
