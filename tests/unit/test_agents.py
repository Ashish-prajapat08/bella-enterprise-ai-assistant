"""Unit tests for bella.agents — Tool interfaces and registry (§58).

All tests run with zero network calls using FakeTool and FakeAgent.

Test coverage:
- ToolRequest / ToolResult / ToolMetadata model validation
- ParameterSchema validation
- StateSlice immutability
- Tool interface contract
- Tool parameter validation
- FakeTool scripted responses and call recording
- FakeAgent property access
- ToolRegistry registration (tools and agents)
- ToolRegistry discovery (list tools, list by agent)
- ToolRegistry authorization checking
- ToolRegistry parameter validation on execute
- ToolRegistry error handling (not found, unauthorized, tool exception)
- Duplicate registration rejection
- Missing tool detection on agent registration
"""

from __future__ import annotations

from typing import Any

import pytest

from bella.agents.base import (
    Agent,
    ParameterSchema,
    StateSlice,
    Tool,
    ToolMetadata,
    ToolRequest,
    ToolResult,
    ToolStatus,
)
from bella.agents.fake import FakeAgent, FakeTool
from bella.agents.registry import ToolRegistry, ToolRegistryError


# ══════════════════════════════════════════════════════════════════════════
# Model Tests
# ══════════════════════════════════════════════════════════════════════════


class TestToolRequest:
    """Verify ToolRequest model validation."""

    def test_minimal_request(self) -> None:
        req = ToolRequest(tool_name="test_tool")
        assert req.tool_name == "test_tool"
        assert req.parameters == {}
        assert req.session_id is None
        assert req.trace_id is None

    def test_full_request(self) -> None:
        req = ToolRequest(
            tool_name="search_vendors",
            parameters={"category": "photography", "max_budget": 5000.0},
            session_id="session-1",
            trace_id="trace-abc",
        )
        assert req.parameters["category"] == "photography"
        assert req.session_id == "session-1"


class TestToolResult:
    """Verify ToolResult model."""

    def test_success_result(self) -> None:
        result = ToolResult(
            tool_name="test_tool",
            status=ToolStatus.SUCCESS,
            data={"total": 42},
        )
        assert result.status == ToolStatus.SUCCESS
        assert result.data["total"] == 42
        assert result.error_message is None

    def test_error_result(self) -> None:
        result = ToolResult(
            tool_name="test_tool",
            status=ToolStatus.ERROR,
            error_message="Something failed",
        )
        assert result.status == ToolStatus.ERROR
        assert result.error_message == "Something failed"

    def test_validation_error_result(self) -> None:
        result = ToolResult(
            tool_name="test_tool",
            status=ToolStatus.VALIDATION_ERROR,
            error_message="Missing required parameter: 'category'",
        )
        assert result.status == ToolStatus.VALIDATION_ERROR

    def test_all_statuses(self) -> None:
        expected = {"success", "error", "validation_error"}
        actual = {s.value for s in ToolStatus}
        assert actual == expected


class TestParameterSchema:
    """Verify ParameterSchema model."""

    def test_required_parameter(self) -> None:
        param = ParameterSchema(
            name="category",
            type="str",
            description="Vendor category",
        )
        assert param.required is True
        assert param.default is None

    def test_optional_parameter(self) -> None:
        param = ParameterSchema(
            name="max_budget",
            type="float",
            description="Maximum budget",
            required=False,
            default=10000.0,
        )
        assert param.required is False
        assert param.default == 10000.0


class TestToolMetadata:
    """Verify ToolMetadata model."""

    def test_minimal_metadata(self) -> None:
        meta = ToolMetadata(
            name="get_budget_summary",
            description="Retrieve the current budget summary",
        )
        assert meta.name == "get_budget_summary"
        assert meta.parameters == []
        assert meta.reads_state == []
        assert meta.writes_state == []
        assert meta.agent_owner is None

    def test_full_metadata(self) -> None:
        meta = ToolMetadata(
            name="update_budget_category",
            description="Create or update a budget category allocation",
            parameters=[
                ParameterSchema(name="category", type="str", description="Category name"),
                ParameterSchema(name="allocated", type="float", description="Amount"),
            ],
            reads_state=["budget_state"],
            writes_state=["budget_state"],
            agent_owner="budget_agent",
        )
        assert len(meta.parameters) == 2
        assert meta.writes_state == ["budget_state"]
        assert meta.agent_owner == "budget_agent"


class TestStateSlice:
    """Verify StateSlice dataclass."""

    def test_empty_slice(self) -> None:
        s = StateSlice()
        assert s.reads == frozenset()
        assert s.writes == frozenset()

    def test_populated_slice(self) -> None:
        s = StateSlice(
            reads=frozenset({"couple_profile", "budget_state"}),
            writes=frozenset({"vendor_matches"}),
        )
        assert "couple_profile" in s.reads
        assert "vendor_matches" in s.writes

    def test_is_frozen(self) -> None:
        s = StateSlice(reads=frozenset({"a"}), writes=frozenset({"b"}))
        with pytest.raises(AttributeError):
            s.reads = frozenset({"c"})  # type: ignore[misc]


# ══════════════════════════════════════════════════════════════════════════
# Tool Interface / Validation Tests
# ══════════════════════════════════════════════════════════════════════════


class TestToolInterface:
    """Verify the Tool abstract interface via FakeTool."""

    def test_fake_tool_implements_interface(self) -> None:
        tool = FakeTool(name="test_tool")
        assert isinstance(tool, Tool)

    def test_name_property(self) -> None:
        tool = FakeTool(name="get_budget_summary")
        assert tool.name == "get_budget_summary"

    def test_metadata_property(self) -> None:
        tool = FakeTool(
            name="search_vendors",
            description="Search for matching vendors",
            reads_state=["couple_profile"],
            writes_state=["vendor_matches"],
        )
        assert tool.metadata.name == "search_vendors"
        assert tool.metadata.reads_state == ["couple_profile"]

    def test_validate_parameters_passes_when_valid(self) -> None:
        tool = FakeTool(
            name="test",
            parameters=[
                ParameterSchema(name="x", type="str", description="required"),
            ],
        )
        result = tool.validate_parameters({"x": "value"})
        assert result is None  # valid

    def test_validate_parameters_fails_when_required_missing(self) -> None:
        tool = FakeTool(
            name="test",
            parameters=[
                ParameterSchema(name="x", type="str", description="required"),
            ],
        )
        result = tool.validate_parameters({})
        assert result is not None
        assert "x" in result

    def test_validate_parameters_allows_optional_missing(self) -> None:
        tool = FakeTool(
            name="test",
            parameters=[
                ParameterSchema(
                    name="x", type="str", description="optional", required=False
                ),
            ],
        )
        result = tool.validate_parameters({})
        assert result is None  # valid — x is optional


# ══════════════════════════════════════════════════════════════════════════
# FakeTool Tests
# ══════════════════════════════════════════════════════════════════════════


class TestFakeTool:
    """Verify FakeTool's scripted behavior and call recording."""

    @pytest.mark.asyncio
    async def test_returns_success_by_default(self) -> None:
        tool = FakeTool(name="test")
        result = await tool.execute(ToolRequest(tool_name="test"))
        assert result.status == ToolStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_returns_configured_data(self) -> None:
        tool = FakeTool(
            name="test", response_data={"total": 100, "remaining": 50}
        )
        result = await tool.execute(ToolRequest(tool_name="test"))
        assert result.data["total"] == 100
        assert result.data["remaining"] == 50

    @pytest.mark.asyncio
    async def test_returns_configured_error(self) -> None:
        tool = FakeTool(name="test", error_message="Something broke")
        result = await tool.execute(ToolRequest(tool_name="test"))
        assert result.status == ToolStatus.ERROR
        assert result.error_message == "Something broke"

    @pytest.mark.asyncio
    async def test_raises_configured_exception(self) -> None:
        tool = FakeTool(name="test", raise_exception=RuntimeError("boom"))
        with pytest.raises(RuntimeError, match="boom"):
            await tool.execute(ToolRequest(tool_name="test"))

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        tool = FakeTool(name="test")
        req = ToolRequest(tool_name="test", parameters={"a": 1})
        await tool.execute(req)
        assert tool.call_count == 1
        assert tool.last_call is req

    @pytest.mark.asyncio
    async def test_reset_clears_calls(self) -> None:
        tool = FakeTool(name="test")
        await tool.execute(ToolRequest(tool_name="test"))
        tool.reset()
        assert tool.call_count == 0
        assert tool.last_call is None


# ══════════════════════════════════════════════════════════════════════════
# FakeAgent Tests
# ══════════════════════════════════════════════════════════════════════════


class TestFakeAgent:
    """Verify FakeAgent's configurable properties."""

    def test_implements_agent_interface(self) -> None:
        agent = FakeAgent()
        assert isinstance(agent, Agent)

    def test_default_values(self) -> None:
        agent = FakeAgent()
        assert agent.name == "fake_agent"
        assert agent.allowed_tools == []

    def test_custom_values(self) -> None:
        agent = FakeAgent(
            name="budget_agent",
            responsibility="Maintain the budget ledger",
            allowed_tools=["get_budget_summary", "update_budget_category"],
            reads=["budget_state"],
            writes=["budget_state"],
        )
        assert agent.name == "budget_agent"
        assert agent.responsibility == "Maintain the budget ledger"
        assert len(agent.allowed_tools) == 2
        assert "budget_state" in agent.state_slice.writes


# ══════════════════════════════════════════════════════════════════════════
# ToolRegistry Registration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestToolRegistryRegistration:
    """Verify tool and agent registration."""

    def test_register_tool(self) -> None:
        registry = ToolRegistry()
        tool = FakeTool(name="get_budget_summary")
        registry.register_tool(tool)
        assert registry.tool_count == 1

    def test_duplicate_tool_raises(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="test_tool"))
        with pytest.raises(ToolRegistryError, match="Duplicate tool"):
            registry.register_tool(FakeTool(name="test_tool"))

    def test_register_agent(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="get_budget_summary"))
        agent = FakeAgent(
            name="budget_agent",
            allowed_tools=["get_budget_summary"],
        )
        registry.register_agent(agent)
        assert registry.agent_count == 1

    def test_duplicate_agent_raises(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="tool_a"))
        agent = FakeAgent(name="agent_1", allowed_tools=["tool_a"])
        registry.register_agent(agent)
        with pytest.raises(ToolRegistryError, match="Duplicate agent"):
            registry.register_agent(agent)

    def test_agent_with_missing_tool_raises(self) -> None:
        registry = ToolRegistry()
        agent = FakeAgent(
            name="budget_agent",
            allowed_tools=["nonexistent_tool"],
        )
        with pytest.raises(ToolRegistryError, match="unregistered tools"):
            registry.register_agent(agent)

    def test_agent_registration_tags_tool_ownership(self) -> None:
        registry = ToolRegistry()
        tool = FakeTool(name="get_budget_summary")
        registry.register_tool(tool)
        agent = FakeAgent(
            name="budget_agent",
            allowed_tools=["get_budget_summary"],
        )
        registry.register_agent(agent)
        assert tool.metadata.agent_owner == "budget_agent"


# ══════════════════════════════════════════════════════════════════════════
# ToolRegistry Discovery Tests
# ══════════════════════════════════════════════════════════════════════════


class TestToolRegistryDiscovery:
    """Verify tool lookup and listing."""

    def _populated_registry(self) -> ToolRegistry:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="get_budget_summary"))
        registry.register_tool(FakeTool(name="update_budget_category"))
        registry.register_tool(FakeTool(name="search_vendors"))

        registry.register_agent(FakeAgent(
            name="budget_agent",
            allowed_tools=["get_budget_summary", "update_budget_category"],
        ))
        registry.register_agent(FakeAgent(
            name="vendor_agent",
            allowed_tools=["search_vendors"],
        ))
        return registry

    def test_get_tool_by_name(self) -> None:
        registry = self._populated_registry()
        tool = registry.get_tool("search_vendors")
        assert tool is not None
        assert tool.name == "search_vendors"

    def test_get_nonexistent_tool_returns_none(self) -> None:
        registry = self._populated_registry()
        assert registry.get_tool("nonexistent") is None

    def test_get_agent_by_name(self) -> None:
        registry = self._populated_registry()
        agent = registry.get_agent("budget_agent")
        assert agent is not None
        assert agent.name == "budget_agent"

    def test_get_nonexistent_agent_returns_none(self) -> None:
        registry = self._populated_registry()
        assert registry.get_agent("nonexistent") is None

    def test_list_all_tools(self) -> None:
        registry = self._populated_registry()
        tools = registry.list_tools()
        assert len(tools) == 3
        names = {t.name for t in tools}
        assert names == {"get_budget_summary", "update_budget_category", "search_vendors"}

    def test_list_tools_for_agent(self) -> None:
        registry = self._populated_registry()
        tools = registry.list_tools_for_agent("budget_agent")
        assert len(tools) == 2
        names = {t.name for t in tools}
        assert names == {"get_budget_summary", "update_budget_category"}

    def test_list_tools_for_unknown_agent_returns_empty(self) -> None:
        registry = self._populated_registry()
        assert registry.list_tools_for_agent("unknown") == []

    def test_list_agents(self) -> None:
        registry = self._populated_registry()
        agents = registry.list_agents()
        assert set(agents) == {"budget_agent", "vendor_agent"}


# ══════════════════════════════════════════════════════════════════════════
# ToolRegistry Authorization Tests
# ══════════════════════════════════════════════════════════════════════════


class TestToolRegistryAuthorization:
    """Verify agent→tool authorization checking."""

    def _populated_registry(self) -> ToolRegistry:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="get_budget_summary"))
        registry.register_tool(FakeTool(name="search_vendors"))

        registry.register_agent(FakeAgent(
            name="budget_agent",
            allowed_tools=["get_budget_summary"],
        ))
        registry.register_agent(FakeAgent(
            name="vendor_agent",
            allowed_tools=["search_vendors"],
        ))
        return registry

    def test_authorized_tool(self) -> None:
        registry = self._populated_registry()
        assert registry.is_authorized("budget_agent", "get_budget_summary") is True

    def test_unauthorized_tool(self) -> None:
        registry = self._populated_registry()
        assert registry.is_authorized("budget_agent", "search_vendors") is False

    def test_unknown_agent_is_unauthorized(self) -> None:
        registry = self._populated_registry()
        assert registry.is_authorized("unknown_agent", "get_budget_summary") is False


# ══════════════════════════════════════════════════════════════════════════
# ToolRegistry Execution Tests
# ══════════════════════════════════════════════════════════════════════════


class TestToolRegistryExecution:
    """Verify the registry's execute gateway."""

    @pytest.mark.asyncio
    async def test_successful_execution(self) -> None:
        registry = ToolRegistry()
        tool = FakeTool(name="test_tool", response_data={"result": 42})
        registry.register_tool(tool)

        result = await registry.execute(ToolRequest(tool_name="test_tool"))
        assert result.status == ToolStatus.SUCCESS
        assert result.data["result"] == 42
        assert tool.call_count == 1

    @pytest.mark.asyncio
    async def test_tool_not_found(self) -> None:
        registry = ToolRegistry()
        result = await registry.execute(ToolRequest(tool_name="nonexistent"))
        assert result.status == ToolStatus.ERROR
        assert "not registered" in result.error_message

    @pytest.mark.asyncio
    async def test_unauthorized_agent(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="tool_a"))
        registry.register_tool(FakeTool(name="tool_b"))
        registry.register_agent(FakeAgent(
            name="agent_1",
            allowed_tools=["tool_a"],
        ))

        result = await registry.execute(
            ToolRequest(tool_name="tool_b"),
            agent_name="agent_1",
        )
        assert result.status == ToolStatus.ERROR
        assert "not authorized" in result.error_message

    @pytest.mark.asyncio
    async def test_authorized_agent_succeeds(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="tool_a"))
        registry.register_agent(FakeAgent(
            name="agent_1",
            allowed_tools=["tool_a"],
        ))

        result = await registry.execute(
            ToolRequest(tool_name="tool_a"),
            agent_name="agent_1",
        )
        assert result.status == ToolStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_parameter_validation_failure(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(
            name="test_tool",
            parameters=[
                ParameterSchema(name="required_param", type="str", description="needed"),
            ],
        ))

        result = await registry.execute(
            ToolRequest(tool_name="test_tool", parameters={})
        )
        assert result.status == ToolStatus.VALIDATION_ERROR
        assert "required_param" in result.error_message

    @pytest.mark.asyncio
    async def test_parameter_validation_passes(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(
            name="test_tool",
            parameters=[
                ParameterSchema(name="x", type="str", description="needed"),
            ],
        ))

        result = await registry.execute(
            ToolRequest(tool_name="test_tool", parameters={"x": "value"})
        )
        assert result.status == ToolStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_tool_exception_is_caught(self) -> None:
        registry = ToolRegistry()
        registry.register_tool(FakeTool(
            name="failing_tool",
            raise_exception=RuntimeError("unexpected crash"),
        ))

        result = await registry.execute(ToolRequest(tool_name="failing_tool"))
        assert result.status == ToolStatus.ERROR
        assert "unexpected crash" in result.error_message

    @pytest.mark.asyncio
    async def test_execution_with_session_and_trace(self) -> None:
        registry = ToolRegistry()
        tool = FakeTool(name="test_tool")
        registry.register_tool(tool)

        req = ToolRequest(
            tool_name="test_tool",
            session_id="sess-1",
            trace_id="trace-abc",
        )
        await registry.execute(req)
        assert tool.last_call.session_id == "sess-1"
        assert tool.last_call.trace_id == "trace-abc"

    @pytest.mark.asyncio
    async def test_no_agent_name_skips_authorization(self) -> None:
        """When agent_name is None, authorization is not checked."""
        registry = ToolRegistry()
        registry.register_tool(FakeTool(name="tool_a"))
        # No agent registered — but agent_name=None should skip the check
        result = await registry.execute(ToolRequest(tool_name="tool_a"))
        assert result.status == ToolStatus.SUCCESS


# ══════════════════════════════════════════════════════════════════════════
# Multi-Agent Multi-Tool Scenario Test
# ══════════════════════════════════════════════════════════════════════════


class TestMultiAgentScenario:
    """Verify a realistic multi-agent, multi-tool registry setup."""

    def _build_registry(self) -> ToolRegistry:
        """Build a registry matching §46-48 tool declarations."""
        registry = ToolRegistry()

        # Budget tools (§46)
        registry.register_tool(FakeTool(
            name="get_budget_summary",
            description="Retrieve the current budget summary",
            reads_state=["budget_state"],
        ))
        registry.register_tool(FakeTool(
            name="update_budget_category",
            description="Create or update a budget category allocation",
            parameters=[
                ParameterSchema(name="category", type="str", description="Category name"),
                ParameterSchema(name="allocated", type="float", description="Amount"),
            ],
            writes_state=["budget_state"],
        ))
        registry.register_tool(FakeTool(
            name="check_overallocation",
            description="Check if budget exceeds total allocation (BR-1)",
            reads_state=["budget_state"],
        ))

        # Vendor tools (§47)
        registry.register_tool(FakeTool(
            name="search_vendors",
            description="Filter and rank vendors by constraints",
            parameters=[
                ParameterSchema(name="category", type="str", description="Vendor category"),
            ],
            reads_state=["couple_profile", "budget_state"],
            writes_state=["vendor_matches"],
        ))
        registry.register_tool(FakeTool(
            name="compute_match_score",
            description="Compute a deterministic match score for a vendor",
            reads_state=["couple_profile"],
        ))

        # Timeline tools (§48)
        registry.register_tool(FakeTool(
            name="create_todo_item",
            description="Create a new todo/milestone item",
            parameters=[
                ParameterSchema(name="title", type="str", description="Todo title"),
            ],
            writes_state=["todo_state"],
        ))
        registry.register_tool(FakeTool(
            name="update_todo_item",
            description="Update an existing todo item's status",
            writes_state=["todo_state"],
        ))
        registry.register_tool(FakeTool(
            name="check_dependency_cycle",
            description="Check for cycles in todo dependencies (BR-4)",
            reads_state=["todo_state"],
        ))
        registry.register_tool(FakeTool(
            name="check_timeline_health",
            description="Check due dates against canonical lead-time windows",
            reads_state=["todo_state", "couple_profile"],
        ))

        # Register agents
        registry.register_agent(FakeAgent(
            name="budget_agent",
            responsibility="Maintain the budget ledger",
            allowed_tools=["get_budget_summary", "update_budget_category", "check_overallocation"],
            reads=["budget_state"],
            writes=["budget_state"],
        ))
        registry.register_agent(FakeAgent(
            name="vendor_agent",
            responsibility="Filter and rank vendor matches",
            allowed_tools=["search_vendors", "compute_match_score"],
            reads=["couple_profile", "budget_state"],
            writes=["vendor_matches"],
        ))
        registry.register_agent(FakeAgent(
            name="timeline_agent",
            responsibility="Maintain timeline and enforce dependencies",
            allowed_tools=["create_todo_item", "update_todo_item", "check_dependency_cycle", "check_timeline_health"],
            reads=["couple_profile", "todo_state"],
            writes=["todo_state"],
        ))

        return registry

    def test_correct_tool_count(self) -> None:
        registry = self._build_registry()
        assert registry.tool_count == 9

    def test_correct_agent_count(self) -> None:
        registry = self._build_registry()
        assert registry.agent_count == 3

    def test_budget_agent_has_three_tools(self) -> None:
        registry = self._build_registry()
        tools = registry.list_tools_for_agent("budget_agent")
        assert len(tools) == 3

    def test_vendor_agent_cannot_use_budget_tools(self) -> None:
        registry = self._build_registry()
        assert registry.is_authorized("vendor_agent", "update_budget_category") is False

    def test_timeline_agent_cannot_use_vendor_tools(self) -> None:
        registry = self._build_registry()
        assert registry.is_authorized("timeline_agent", "search_vendors") is False

    @pytest.mark.asyncio
    async def test_cross_agent_execution_blocked(self) -> None:
        registry = self._build_registry()
        result = await registry.execute(
            ToolRequest(tool_name="search_vendors"),
            agent_name="budget_agent",
        )
        assert result.status == ToolStatus.ERROR
        assert "not authorized" in result.error_message

    @pytest.mark.asyncio
    async def test_own_tool_execution_succeeds(self) -> None:
        registry = self._build_registry()
        result = await registry.execute(
            ToolRequest(
                tool_name="update_budget_category",
                parameters={"category": "photography", "allocated": 5000.0},
            ),
            agent_name="budget_agent",
        )
        assert result.status == ToolStatus.SUCCESS

    def test_tool_ownership_is_tagged(self) -> None:
        registry = self._build_registry()
        tool = registry.get_tool("search_vendors")
        assert tool.metadata.agent_owner == "vendor_agent"
