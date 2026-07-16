"""Production AgentInvoker — deterministic tool routing and execution.

Bridges the gap between the Planner (which dispatches agents) and
the Tool layer (which executes domain logic). The Planner produces
PlanSteps with agent_name and extracted parameters; this invoker
selects the correct tool on the agent and executes it.

Responsibilities:
- Select the correct tool via deterministic routing rules
- Delegate parameter translation to ParameterMapper
- Execute the tool
- Delegate ToolResult formatting to response_formatter

This module does NOT modify WorkflowEngine, PlannerAgent, Agent
interfaces, or any Tool implementation.
"""

from __future__ import annotations

import logging
from typing import Any

from bella.agents.base import Agent, Tool, ToolRequest
from bella.memory.state import ConversationState
from bella.orchestration.models import PlanStep
from bella.orchestration.parameter_mapper import ParameterMapper
from bella.orchestration.response_formatter import format_tool_result

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════
# Tool Routing Rules
# ═══════════════════════════════════════════════════════════════════════

# Keys whose presence in step.parameters triggers a specific tool
_BUDGET_CATEGORY_KEYS = {"category", "allocated", "spent", "category_from", "category_to"}
_VENDOR_SEARCH_KEYS = {"vendor_category"}
_TIMELINE_WRITE_KEYS = {"todo_title", "milestone", "task"}
_KNOWLEDGE_QUERY_KEYS = {"topic", "question"}

def _select_tool_for_budget(tools: list[Tool], params: dict[str, Any]) -> Tool:
    """Route budget_agent to the correct tool based on parameters."""
    tool_map = {t.name: t for t in tools}

    if params.get("action") == "check_overallocation":
        target = tool_map.get("check_overallocation")
        if target:
            return target

    if params.get("action") == "recommend":
        target = tool_map.get("recommend_allocations")
        if target:
            return target

    # If updating a specific category
    if _BUDGET_CATEGORY_KEYS & params.keys():
        target = tool_map.get("update_budget_category")
        if target:
            return target

    # If setting total budget without a category
    if "budget_amount" in params or "total_budget" in params:
        target = tool_map.get("recommend_allocations")
        if target:
            return target

    target = tool_map.get("get_budget_summary")
    if target:
        return target

    return tools[0]


def _select_tool_for_vendor(tools: list[Tool], params: dict[str, Any]) -> Tool:
    """Route vendor_agent to the correct tool based on parameters."""
    tool_map = {t.name: t for t in tools}

    if _VENDOR_SEARCH_KEYS & params.keys():
        target = tool_map.get("search_vendors")
        if target:
            return target

    target = tool_map.get("compute_match_score")
    if target:
        return target

    return tools[0]


def _select_tool_for_timeline(tools: list[Tool], params: dict[str, Any]) -> Tool:
    """Route timeline_agent to the correct tool based on parameters."""
    tool_map = {t.name: t for t in tools}

    if params.get("action") == "complete":
        target = tool_map.get("complete_todo")
        if target:
            return target

    if _TIMELINE_WRITE_KEYS & params.keys():
        target = tool_map.get("add_milestone")
        if target:
            return target

    if params.get("action") == "list":
        target = tool_map.get("get_todo_list")
        if target:
            return target

    target = tool_map.get("get_timeline_health")
    if target:
        return target

    return tools[0]


def _select_tool_for_knowledge(tools: list[Tool], params: dict[str, Any]) -> Tool:
    """Route knowledge_agent to the correct tool based on parameters."""
    tool_map = {t.name: t for t in tools}

    if _KNOWLEDGE_QUERY_KEYS & params.keys():
        target = tool_map.get("synthesize_knowledge")
        if target:
            return target

    target = tool_map.get("graph_lookup")
    if target:
        return target

    return tools[0]


# Agent name → routing function
_TOOL_ROUTERS: dict[str, Any] = {
    "budget_agent": _select_tool_for_budget,
    "vendor_agent": _select_tool_for_vendor,
    "timeline_agent": _select_tool_for_timeline,
    "knowledge_agent": _select_tool_for_knowledge,
}


# ═══════════════════════════════════════════════════════════════════════
# ProductionAgentInvoker
# ═══════════════════════════════════════════════════════════════════════


class ProductionAgentInvoker:
    """Deterministic tool-routing invoker for the WorkflowEngine.

    Matches the ``AgentInvoker`` signature::

        (Agent, PlanStep, ConversationState) -> Awaitable[str]

    Workflow:
    1. Select the correct tool on the dispatched agent.
    2. Delegate parameter translation to ``ParameterMapper``.
    3. Build a ``ToolRequest`` and execute the tool.
    4. Format ``ToolResult`` into concise natural-language text.
    """

    def __init__(self, mapper: ParameterMapper | None = None) -> None:
        """Initialise with an optional ParameterMapper override.

        Args:
            mapper: Custom mapper for testing. Defaults to the
                    standard ``ParameterMapper()``.
        """
        self._mapper = mapper or ParameterMapper()

    async def invoke(
        self,
        agent: Agent,
        step: PlanStep,
        state: ConversationState,
    ) -> str:
        """Execute the appropriate tool on the given agent.

        Args:
            agent: The domain agent to invoke.
            step: The PlanStep with extracted parameters.
            state: The current ConversationState.

        Returns:
            A human-readable string summarising the tool's result.
        """
        tools = agent.tools
        if not tools:
            return f"Agent '{agent.name}' has no tools registered."

        # 1. Select tool via deterministic routing
        tool = self._select_tool(agent.name, tools, step.parameters)

        logger.info(
            "ProductionInvoker: %s → %s (params=%s)",
            agent.name,
            tool.name,
            list(step.parameters.keys()),
        )

        # 2. Translate parameters
        logger.info("Before mapper: %s", step.parameters)
        mapped_params = self._mapper.map(
            agent_name=agent.name,
            tool_name=tool.name,
            planner_params=step.parameters,
            state=state,
        )
        logger.info("After mapper: %s", mapped_params)

        # 3. Build ToolRequest and execute
        request = ToolRequest(
            tool_name=tool.name,
            parameters=mapped_params,
            session_id=state.session_id,
        )

        try:
            result = await tool.execute(request)
        except Exception as exc:
            logger.error(
                "ProductionInvoker: %s.%s raised: %s",
                agent.name,
                tool.name,
                exc,
                exc_info=True,
            )
            return f"Error executing {tool.name}: {exc}"

        # 4. Format response
        return format_tool_result(tool.name, result)

    # ── Private helpers ───────────────────────────────────────────

    @staticmethod
    def _select_tool(
        agent_name: str,
        tools: list[Tool],
        params: dict[str, Any],
    ) -> Tool:
        """Select the right tool using the routing table."""
        router = _TOOL_ROUTERS.get(agent_name)
        if router:
            return router(tools, params)
        return tools[0]
