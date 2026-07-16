"""Unit tests for the Workflow Engine (§51)."""
import os
import sys
import copy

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
from bella.agents.base import Agent, StateSlice
from bella.orchestration.workflow import StateBoundaryViolationError
from bella.orchestration.models import PlanStep


class MockMutatingAgent(Agent):
    @property
    def name(self) -> str: return "mutating_agent"
    
    @property
    def responsibility(self) -> str: return "Mutates state legally."
    
    @property
    def allowed_tools(self) -> list[str]: return []
    
    @property
    def state_slice(self) -> StateSlice:
        return StateSlice(writes=frozenset({"budget_state"}))


class MockViolatingAgent(Agent):
    @property
    def name(self) -> str: return "violating_agent"
    
    @property
    def responsibility(self) -> str: return "Mutates state illegally."
    
    @property
    def allowed_tools(self) -> list[str]: return []
    
    @property
    def state_slice(self) -> StateSlice:
        return StateSlice(writes=frozenset({"vendor_matches"}))


@test("WorkflowEngine: Topological Sort (Linear)")
def test_topological_sort_linear():
    container = Container.for_testing()
    engine = container.workflow_engine
    
    steps = [
        PlanStep(step_id="3", agent_name="C", reason="", depends_on=["2"]),
        PlanStep(step_id="1", agent_name="A", reason="", depends_on=[]),
        PlanStep(step_id="2", agent_name="B", reason="", depends_on=["1"]),
    ]
    
    # Needs to access the private method for unit testing
    sorted_steps = engine._topological_sort(steps)
    assert [s.step_id for s in sorted_steps] == ["1", "2", "3"]


@test("WorkflowEngine: Topological Sort (Branching)")
def test_topological_sort_branching():
    container = Container.for_testing()
    engine = container.workflow_engine
    
    steps = [
        PlanStep(step_id="4", agent_name="D", reason="", depends_on=["2", "3"]),
        PlanStep(step_id="1", agent_name="A", reason="", depends_on=[]),
        PlanStep(step_id="3", agent_name="C", reason="", depends_on=["1"]),
        PlanStep(step_id="2", agent_name="B", reason="", depends_on=["1"]),
    ]
    
    sorted_steps = engine._topological_sort(steps)
    # 1 must be first, 4 must be last
    assert sorted_steps[0].step_id == "1"
    assert sorted_steps[-1].step_id == "4"


import asyncio

@test("WorkflowEngine: State Boundary Enforcement (Valid)")
def test_enforce_state_slice_valid():
    container = Container.for_testing()
    engine = container.workflow_engine
    
    agent = MockMutatingAgent()
    
    async def _run():
        session = await container.session_store.create_session()
        state = await container.session_store.load_conversation_state(session.id)
        pre_dict = state.model_dump()
        
        # Mutate legally
        working = state.model_copy(deep=True)
        working.budget_state = []
        
        # Should not raise
        engine._enforce_state_slice(agent, pre_dict, working)
    
    asyncio.run(_run())


@test("WorkflowEngine: State Boundary Enforcement (Invalid)")
def test_enforce_state_slice_invalid():
    container = Container.for_testing()
    engine = container.workflow_engine
    
    agent = MockViolatingAgent()
    
    async def _run():
        session = await container.session_store.create_session()
        state = await container.session_store.load_conversation_state(session.id)
        pre_dict = state.model_dump()
        
        # Mutate ILLEGALLY (agent is only allowed to write vendor_matches, but writes turn_count)
        working = state.model_copy(deep=True)
        working.turn_count = 999
        
        try:
            engine._enforce_state_slice(agent, pre_dict, working)
            assert False, "Should have raised StateBoundaryViolationError"
        except StateBoundaryViolationError as e:
            assert "turn_count" in str(e)
            
    asyncio.run(_run())


if __name__ == "__main__":
    print("\nRunning Workflow Engine Tests...\n")
    run_tests()
    print(f"\n{'='*70}")
    print(f"Results: {passed} passed, {failed} failed out of {passed+failed} tests")
    if errors:
        print(f"\nFailed tests:")
        for name, e in errors:
            print(f"  ✗ {name}:\n{e}")
    print(f"{'='*70}")
    sys.exit(0 if failed == 0 else 1)
