"""Fake tools and agents for zero-network unit testing (§58, EG-4).

Provides fully deterministic, scriptable implementations of the Tool
and Agent interfaces. Used by:

- Agent unit tests (test an agent's logic with fake tools)
- Registry tests (test registration, discovery, authorization)
- Integration tests (test full pipelines without real business logic)
- Container.for_testing() (wire a pre-populated registry)
"""

from __future__ import annotations

from typing import Any, Optional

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


class FakeTool(Tool):
    """Deterministic, scriptable tool for unit testing.

    Returns a configured response (or error) for every execution.
    Records all calls for assertion.
    """

    def __init__(
        self,
        name: str,
        *,
        description: str = "A fake tool for testing",
        parameters: list[ParameterSchema] | None = None,
        reads_state: list[str] | None = None,
        writes_state: list[str] | None = None,
        response_data: dict[str, Any] | None = None,
        error_message: str | None = None,
        raise_exception: Exception | None = None,
    ) -> None:
        """Initialize a fake tool.

        Args:
            name: Unique tool name.
            description: Tool description for metadata.
            parameters: Parameter schema declarations.
            reads_state: State fields this tool reads.
            writes_state: State fields this tool writes.
            response_data: Data to return on success. Default empty.
            error_message: If set, every call returns ERROR status.
            raise_exception: If set, every call raises this exception
                (to test the registry's exception-catching behavior).
        """
        self._metadata = ToolMetadata(
            name=name,
            description=description,
            parameters=parameters or [],
            reads_state=reads_state or [],
            writes_state=writes_state or [],
        )
        self._response_data = response_data or {}
        self._error_message = error_message
        self._raise_exception = raise_exception
        self._calls: list[ToolRequest] = []

    @property
    def metadata(self) -> ToolMetadata:
        """Return the fake tool's metadata."""
        return self._metadata

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Return the configured response or error."""
        self._calls.append(request)

        if self._raise_exception is not None:
            raise self._raise_exception

        if self._error_message is not None:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.ERROR,
                error_message=self._error_message,
            )

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=self._response_data,
        )

    # ── Test inspection API ──────────────────────────────────────────

    @property
    def call_count(self) -> int:
        """Number of times execute() has been called."""
        return len(self._calls)

    @property
    def calls(self) -> list[ToolRequest]:
        """All requests received, in order."""
        return list(self._calls)

    @property
    def last_call(self) -> Optional[ToolRequest]:
        """The most recent request, or None if never called."""
        return self._calls[-1] if self._calls else None

    def reset(self) -> None:
        """Clear call history."""
        self._calls.clear()


class FakeAgent(Agent):
    """Deterministic agent for unit testing.

    Provides a fully configured agent with declared name,
    responsibility, allowed tools, and state slice.
    """

    def __init__(
        self,
        name: str = "fake_agent",
        *,
        responsibility: str = "A fake agent for testing",
        allowed_tools: list[str] | None = None,
        reads: list[str] | None = None,
        writes: list[str] | None = None,
    ) -> None:
        self._name = name
        self._responsibility = responsibility
        self._allowed_tools = allowed_tools or []
        self._state_slice = StateSlice(
            reads=frozenset(reads or []),
            writes=frozenset(writes or []),
        )

    @property
    def name(self) -> str:
        """Return the fake agent's name."""
        return self._name

    @property
    def responsibility(self) -> str:
        """Return the fake agent's responsibility."""
        return self._responsibility

    @property
    def allowed_tools(self) -> list[str]:
        """Return the fake agent's allowed tool names."""
        return self._allowed_tools

    @property
    def state_slice(self) -> StateSlice:
        """Return the fake agent's state slice."""
        return self._state_slice
