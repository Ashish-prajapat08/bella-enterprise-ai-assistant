"""Vendor Agent — vendor discovery, scoring, and recommendation (§47).

The Vendor Agent owns the vendor_matches slice of ConversationState (§53).
It is responsible for:

- Matching vendors to couple preferences
- Scoring using deterministic, decomposable logic (BR-5)
- Ranking and recommending with full explanations
- Abstaining when confidence is below the floor

The Vendor Agent NEVER:
- Manages conversations (Planner)
- Orchestrates workflows (Workflow Engine)
- Calculates budgets (Budget Agent)
- Manages timelines (Timeline Agent)

State slice (§53):
- Reads: couple_profile, budget_state
- Writes: vendor_matches only
"""

from __future__ import annotations

from bella.agents.base import Agent, StateSlice
from bella.agents.vendor.tools import ComputeMatchScoreTool, SearchVendorsTool
from bella.memory.models import Vendor


class VendorAgent(Agent):
    """Vendor Agent implementation (§47).

    Owns two tools for vendor discovery and scoring. All scores
    are deterministic — computed in scoring.py and engine.py.

    The vendor dataset and confidence floor are injected at
    construction time, allowing configuration without code changes.
    """

    def __init__(
        self,
        vendor_dataset: list[Vendor] | None = None,
        confidence_floor: float = 0.60,
    ) -> None:
        self._search_tool = SearchVendorsTool(
            vendor_dataset=vendor_dataset,
            confidence_floor=confidence_floor,
        )
        self._score_tool = ComputeMatchScoreTool()
        self._tools = [self._search_tool, self._score_tool]

    @property
    def name(self) -> str:
        return "vendor_agent"

    @property
    def responsibility(self) -> str:
        return (
            "Match, score, rank, and recommend vendors based on "
            "couple preferences using deterministic, explainable logic."
        )

    @property
    def allowed_tools(self) -> list[str]:
        return [t.name for t in self._tools]

    @property
    def state_slice(self) -> StateSlice:
        return StateSlice(
            reads=frozenset({"couple_profile", "budget_state"}),
            writes=frozenset({"vendor_matches"}),
        )

    @property
    def tools(self) -> list:
        """Return the agent's tool instances for registry registration."""
        return list(self._tools)
