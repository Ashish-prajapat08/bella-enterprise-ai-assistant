"""Knowledge Agent implementation (§49, §40).

The Knowledge Agent owns the RAG pipeline and vendor/style relationship graph.
It provides structured, cited knowledge for the Planner to use.

State slice (§53):
- Reads: todo_state (to infer planning stage per US-4)
- Writes: citations
"""

from __future__ import annotations

from bella.agents.base import Agent, StateSlice
from bella.agents.knowledge.tools import (
    GradeContextRelevanceTool,
    GraphLookupTool,
    RerankCandidatesTool,
    RetrieveHybridTool,
)

from bella.llm.base import LLMGateway

class KnowledgeAgent(Agent):
    """Knowledge Agent (§49)."""

    def __init__(self, llm_gateway: LLMGateway) -> None:
        from bella.agents.knowledge.tools import SynthesizeKnowledgeTool
        
        self._tools = [
            RetrieveHybridTool(),
            RerankCandidatesTool(),
            GradeContextRelevanceTool(),
            GraphLookupTool(),
            SynthesizeKnowledgeTool(llm_gateway),
        ]

    @property
    def name(self) -> str:
        return "knowledge_agent"

    @property
    def responsibility(self) -> str:
        return (
            "Retrieve enterprise knowledge, rank retrieved documents, "
            "return citations, report confidence, and traverse relationship graphs."
        )

    @property
    def allowed_tools(self) -> list[str]:
        return [t.name for t in self._tools]

    @property
    def state_slice(self) -> StateSlice:
        return StateSlice(
            reads=frozenset({"todo_state"}),
            writes=frozenset({"citations"}),
        )

    @property
    def tools(self) -> list:
        """Return the agent's tool instances for registry registration."""
        return list(self._tools)
