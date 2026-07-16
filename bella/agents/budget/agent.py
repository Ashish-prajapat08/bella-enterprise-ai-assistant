"""Budget Agent — budget planning, allocation, and optimization (§46).

The Budget Agent owns the budget_state slice of ConversationState (§53).
It is responsible for:

- Maintaining the budget ledger (BudgetCategory records)
- Computing accurate summaries (all numbers deterministic, BR-7, EG-5)
- Detecting overallocation (BR-1)
- Recommending balanced allocations with explanations
- Identifying cost-saving opportunities

The Budget Agent NEVER:
- Orchestrates workflows (Workflow Engine)
- Decides which agents to invoke (Planner)
- Searches vendors (Vendor Agent)
- Manages timelines (Timeline Agent)
- Retrieves knowledge (Knowledge Agent)
- Talks directly to the user (Planner merges replies)

State slice (§53):
- Reads: budget_state, couple_profile
- Writes: budget_state only
"""

from __future__ import annotations

from bella.agents.base import Agent, StateSlice
from bella.agents.budget.tools import (
    CheckOverallocationTool,
    FindSavingsTool,
    GetBudgetSummaryTool,
    RecommendAllocationsTool,
    UpdateBudgetCategoryTool,
)


class BudgetAgent(Agent):
    """Budget Agent implementation (§46).

    Owns five tools for budget management. All arithmetic is
    deterministic — computed in engine.py, never by the LLM.

    The agent is instantiated by the Container and registered
    with the ToolRegistry at startup. The Workflow Engine invokes
    its tools at runtime based on the Planner's ExecutionPlan.
    """

    def __init__(self) -> None:
        # Pre-instantiate tools for registration
        self._tools = [
            GetBudgetSummaryTool(),
            UpdateBudgetCategoryTool(),
            CheckOverallocationTool(),
            RecommendAllocationsTool(),
            FindSavingsTool(),
        ]

    @property
    def name(self) -> str:
        return "budget_agent"

    @property
    def responsibility(self) -> str:
        return (
            "Maintain the budget ledger, produce accurate summaries, "
            "detect overallocation, and recommend balanced allocations."
        )

    @property
    def allowed_tools(self) -> list[str]:
        return [t.name for t in self._tools]

    @property
    def state_slice(self) -> StateSlice:
        return StateSlice(
            reads=frozenset({"budget_state", "couple_profile"}),
            writes=frozenset({"budget_state", "couple_profile"}),
        )

    @property
    def tools(self) -> list:
        """Return the agent's tool instances for registry registration."""
        return list(self._tools)
