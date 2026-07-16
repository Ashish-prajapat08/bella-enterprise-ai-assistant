"""Tool Registry — discovery, validation, and lookup (§44).

The registry is the single source of truth for what tools exist, who
owns them, and whether an agent is allowed to invoke a given tool.
Constructed once at startup and injected via the Container (§33).

Responsibilities:
1. Registration: tools register themselves with metadata.
2. Discovery: the Planner and prompt construction can enumerate
   available tools per agent.
3. Validation: ensures no duplicate tool names, and that every tool
   declared in an agent's ``allowed_tools`` actually exists.
4. Execution gateway: the ``execute()`` method validates parameters,
   checks agent authorization, and delegates to the tool.

Open/Closed:
    Adding a new tool means calling ``register(tool)`` — no existing
    code changes. Adding a new agent means registering its tools and
    calling ``register_agent()`` — no existing code changes.
"""

from __future__ import annotations

import logging
from typing import Optional

from bella.agents.base import (
    Agent,
    Tool,
    ToolMetadata,
    ToolRequest,
    ToolResult,
    ToolStatus,
)

logger = logging.getLogger(__name__)


class ToolRegistryError(Exception):
    """Raised when tool registration or lookup fails."""


class ToolRegistry:
    """Centralized registry for tool discovery and execution (§44).

    The registry enforces two invariants:
    1. Tool names are globally unique — duplicate registration is an error.
    2. Agent → tool binding is explicit — an agent can only execute tools
       listed in its ``allowed_tools``.
    """

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}
        self._agents: dict[str, Agent] = {}
        self._agent_tools: dict[str, list[str]] = {}

    # ── Registration ─────────────────────────────────────────────────

    def register_tool(self, tool: Tool) -> None:
        """Register a tool by its metadata name.

        Raises:
            ToolRegistryError: If a tool with the same name is already
                registered.
        """
        name = tool.name
        if name in self._tools:
            raise ToolRegistryError(
                f"Duplicate tool registration: '{name}' is already registered"
            )
        self._tools[name] = tool
        logger.info("Tool registered: %s", name)

    def register_agent(self, agent: Agent) -> None:
        """Register an agent and validate its allowed_tools against the registry.

        All tools in the agent's ``allowed_tools`` must already be
        registered before the agent is registered. This ensures the
        system is fully wired at startup, not discovered at runtime.

        Raises:
            ToolRegistryError: If the agent references a tool that
                is not registered, or if the agent is already registered.
        """
        name = agent.name
        if name in self._agents:
            raise ToolRegistryError(
                f"Duplicate agent registration: '{name}' is already registered"
            )

        missing = [t for t in agent.allowed_tools if t not in self._tools]
        if missing:
            raise ToolRegistryError(
                f"Agent '{name}' references unregistered tools: {missing}"
            )

        self._agents[name] = agent
        self._agent_tools[name] = list(agent.allowed_tools)

        # Tag each tool with its owning agent
        for tool_name in agent.allowed_tools:
            tool = self._tools[tool_name]
            if tool.metadata.agent_owner is None:
                # Use object.__setattr__ because ToolMetadata is a Pydantic model
                object.__setattr__(tool.metadata, "agent_owner", name)

        logger.info(
            "Agent registered: %s (tools: %s)",
            name,
            agent.allowed_tools,
        )

    # ── Discovery ────────────────────────────────────────────────────

    def get_tool(self, tool_name: str) -> Optional[Tool]:
        """Look up a tool by name. Returns None if not found."""
        return self._tools.get(tool_name)

    def get_agent(self, agent_name: str) -> Optional[Agent]:
        """Look up an agent by name. Returns None if not found."""
        return self._agents.get(agent_name)

    def list_tools(self) -> list[ToolMetadata]:
        """Return metadata for all registered tools."""
        return [tool.metadata for tool in self._tools.values()]

    def list_tools_for_agent(self, agent_name: str) -> list[ToolMetadata]:
        """Return metadata for tools available to a specific agent.

        Returns an empty list if the agent is not registered.
        """
        tool_names = self._agent_tools.get(agent_name, [])
        return [
            self._tools[name].metadata
            for name in tool_names
            if name in self._tools
        ]

    def list_agents(self) -> list[str]:
        """Return names of all registered agents."""
        return list(self._agents.keys())

    @property
    def tool_count(self) -> int:
        """Number of registered tools."""
        return len(self._tools)

    @property
    def agent_count(self) -> int:
        """Number of registered agents."""
        return len(self._agents)

    # ── Execution ────────────────────────────────────────────────────

    def is_authorized(self, agent_name: str, tool_name: str) -> bool:
        """Check if an agent is allowed to invoke a given tool."""
        return tool_name in self._agent_tools.get(agent_name, [])

    async def execute(
        self,
        request: ToolRequest,
        *,
        agent_name: Optional[str] = None,
    ) -> ToolResult:
        """Execute a tool by name, with optional agent authorization check.

        Steps:
        1. Look up the tool in the registry.
        2. If ``agent_name`` is provided, verify authorization.
        3. Validate parameters against the tool's declared schema.
        4. Delegate to the tool's ``execute()`` method.

        Returns a ToolResult — never raises. Errors are structured
        in the result per §34 layer 1.
        """
        tool = self._tools.get(request.tool_name)
        if tool is None:
            logger.error("Tool not found: %s", request.tool_name)
            return ToolResult(
                tool_name=request.tool_name,
                status=ToolStatus.ERROR,
                error_message=f"Tool '{request.tool_name}' is not registered",
            )

        # Authorization check
        if agent_name is not None and not self.is_authorized(agent_name, request.tool_name):
            logger.warning(
                "Agent '%s' is not authorized to invoke tool '%s'",
                agent_name,
                request.tool_name,
            )
            return ToolResult(
                tool_name=request.tool_name,
                status=ToolStatus.ERROR,
                error_message=(
                    f"Agent '{agent_name}' is not authorized to invoke "
                    f"tool '{request.tool_name}'"
                ),
            )

        # Parameter validation
        validation_error = tool.validate_parameters(request.parameters)
        if validation_error is not None:
            logger.warning(
                "Parameter validation failed for tool '%s': %s",
                request.tool_name,
                validation_error,
            )
            return ToolResult(
                tool_name=request.tool_name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message=validation_error,
            )

        # Execute
        logger.info(
            "Executing tool: %s (session=%s, trace=%s)",
            request.tool_name,
            request.session_id,
            request.trace_id,
        )

        try:
            result = await tool.execute(request)
        except Exception as e:
            logger.error(
                "Tool '%s' raised an unexpected exception: %s",
                request.tool_name,
                e,
                exc_info=True,
            )
            return ToolResult(
                tool_name=request.tool_name,
                status=ToolStatus.ERROR,
                error_message=f"Tool execution failed: {e}",
            )

        return result
