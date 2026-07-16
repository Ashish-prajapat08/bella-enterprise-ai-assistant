"""Timeline Agent — timeline planning, scheduling, and risk detection (§48).

The Timeline Agent owns the timeline slice of ConversationState (§53).
It is responsible for:

- Generating structured planning milestones.
- Validating the dependency graph (BR-4).
- Detecting planning bottlenecks and missing prerequisites.
- Estimating timeline health and risk levels.
- Recommending concrete next actions based on the DAG.

The Timeline Agent NEVER:
- Manages conversations (Planner)
- Orchestrates workflows (Workflow Engine)
- Calculates budgets (Budget Agent)
- Recommends specific vendors (Vendor Agent)

State slice (§53):
- Reads: todo_state, couple_profile
- Writes: todo_state only
"""

from __future__ import annotations

from bella.agents.base import Agent, StateSlice
from bella.agents.timeline.tools import (
    AddMilestoneTool,
    GetTimelineHealthTool,
    GetTimelineRecommendationTool,
    GetTodoListTool,
    CompleteTodoTool,
)


class TimelineAgent(Agent):
    """Timeline Agent implementation (§48).

    Owns three tools for timeline management. All scheduling and
    dependency logic is deterministic — computed in engine.py.
    """

    def __init__(self) -> None:
        self._tools = [
            GetTimelineHealthTool(),
            GetTimelineRecommendationTool(),
            AddMilestoneTool(),
            GetTodoListTool(),
            CompleteTodoTool(),
        ]

    @property
    def name(self) -> str:
        return "timeline_agent"

    @property
    def responsibility(self) -> str:
        return (
            "Own planning timelines, validate task dependencies (DAG), "
            "detect planning risks, and recommend next actions."
        )

    @property
    def allowed_tools(self) -> list[str]:
        return [t.name for t in self._tools]

    @property
    def state_slice(self) -> StateSlice:
        return StateSlice(
            reads=frozenset({"todo_state", "couple_profile"}),
            writes=frozenset({"todo_state"}),
        )

    @property
    def tools(self) -> list:
        """Return the agent's tool instances for registry registration."""
        return list(self._tools)
