"""Shared agent contract, tool interface, and tool metadata models (§44).

This module defines three core abstractions:

1. **Tool** — the interface every domain tool implements. A tool is a
   single-purpose, strongly-typed function that reads/writes a specific
   slice of ConversationState. Tools contain the actual business logic
   (budget arithmetic, vendor scoring, etc.) but this module only defines
   the contract — implementations live in their respective agent modules.

2. **ToolMetadata** — describes a tool for discovery, validation, and
   prompt construction. Every tool self-describes its name, description,
   parameter schema, and which state fields it reads/writes.

3. **Agent** — the interface every domain agent implements. An agent
   declares its name, responsibility (one sentence, §25), allowed tools,
   and state slice. The Workflow Engine (§51) enforces state-slice write
   boundaries; this module declares them.

Design invariant (§44):
    No agent may write a state field outside its declared slice.
    Read access is unrestricted; write access is exclusive.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ══════════════════════════════════════════════════════════════════════════
# Tool Request / Response Models
# ══════════════════════════════════════════════════════════════════════════


class ToolRequest(BaseModel):
    """Typed request to execute a tool.

    Carries the tool name, input parameters, and execution context
    (session_id, trace_id) for observability (§36).
    """

    tool_name: str = Field(description="The registered name of the tool to invoke")
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Input parameters for the tool, matching its declared schema",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Session context for observability (§36)",
    )
    trace_id: Optional[str] = Field(
        default=None,
        description="Correlation ID for observability (§36)",
    )


class ToolStatus(str, Enum):
    """Outcome status of a tool execution."""

    SUCCESS = "success"
    ERROR = "error"
    VALIDATION_ERROR = "validation_error"


class ToolResult(BaseModel):
    """Typed response from a tool execution.

    Every tool returns a ToolResult — never a raw dict, never a bare
    exception. Errors are structured, not thrown (§34, layer 1).
    """

    tool_name: str = Field(description="The tool that produced this result")
    status: ToolStatus = Field(description="Outcome of the execution")
    data: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured output data from the tool",
    )
    error_message: Optional[str] = Field(
        default=None,
        description="Human-readable error description when status != SUCCESS",
    )


# ══════════════════════════════════════════════════════════════════════════
# Tool Metadata
# ══════════════════════════════════════════════════════════════════════════


class ParameterSchema(BaseModel):
    """Describes a single parameter a tool accepts.

    Used for validation before execution and for prompt construction
    (so the LLM knows what arguments to pass).
    """

    name: str = Field(description="Parameter name")
    type: str = Field(description="Python type hint as a string (e.g., 'str', 'float')")
    description: str = Field(description="What this parameter does")
    required: bool = Field(default=True, description="Whether the parameter is required")
    default: Optional[Any] = Field(default=None, description="Default value if not required")


class ToolMetadata(BaseModel):
    """Self-describing metadata for a registered tool (§44).

    Every tool declares this at construction time. The registry uses
    it for discovery, and agents use it for prompt construction.
    """

    name: str = Field(
        description="Unique, verb-prefixed tool name (§26), e.g. 'get_budget_summary'",
    )
    description: str = Field(
        description="One-sentence description of what the tool does (§25)",
    )
    parameters: list[ParameterSchema] = Field(
        default_factory=list,
        description="Ordered list of parameters the tool accepts",
    )
    reads_state: list[str] = Field(
        default_factory=list,
        description="ConversationState fields this tool reads",
    )
    writes_state: list[str] = Field(
        default_factory=list,
        description="ConversationState fields this tool writes",
    )
    agent_owner: Optional[str] = Field(
        default=None,
        description="The agent that owns this tool (set by the registry)",
    )


# ══════════════════════════════════════════════════════════════════════════
# Tool Interface
# ══════════════════════════════════════════════════════════════════════════


class Tool(ABC):
    """Contract that every domain tool implements.

    A tool is a single-purpose function with:
    - A declared name (verb-prefixed, §26)
    - Self-describing metadata (for discovery and prompt construction)
    - A typed execute method (ToolRequest → ToolResult)

    Tools contain business logic (budget math, vendor scoring, etc.)
    but this interface imposes no opinion on that logic. Implementations
    live in their respective agent modules (§46-50).
    """

    @property
    @abstractmethod
    def metadata(self) -> ToolMetadata:
        """Return the tool's self-describing metadata."""

    @property
    def name(self) -> str:
        """Convenience accessor for the tool's registered name."""
        return self.metadata.name

    @abstractmethod
    async def execute(self, request: ToolRequest) -> ToolResult:
        """Execute the tool with the given parameters.

        Returns:
            ToolResult with status SUCCESS on success, or ERROR/
            VALIDATION_ERROR on failure. Never raises — errors are
            structured in the result (§34, layer 1).
        """

    def validate_parameters(self, parameters: dict[str, Any]) -> Optional[str]:
        """Validate parameters against the declared schema.

        Returns None if valid, or a human-readable error message if not.
        Default implementation checks required parameters are present.
        Tools may override for domain-specific validation.
        """
        for param in self.metadata.parameters:
            if param.required and param.name not in parameters:
                return f"Missing required parameter: '{param.name}'"
        return None


# ══════════════════════════════════════════════════════════════════════════
# State Slice Declaration
# ══════════════════════════════════════════════════════════════════════════


@dataclass(frozen=True)
class StateSlice:
    """Declares which ConversationState fields an agent may read and write (§53).

    Read access is unrestricted by convention — agents read whatever
    state they need. Write access is exclusive — enforced at the Workflow
    Engine boundary (§51), declared here so it can be validated at startup.
    """

    reads: frozenset[str] = field(default_factory=frozenset)
    writes: frozenset[str] = field(default_factory=frozenset)


# ══════════════════════════════════════════════════════════════════════════
# Agent Interface
# ══════════════════════════════════════════════════════════════════════════


class Agent(ABC):
    """Contract that every BELLA agent implements (§44).

    An agent declares:
    - ``name``: unique identifier
    - ``responsibility``: one sentence (§25)
    - ``allowed_tools``: names of tools it may invoke
    - ``state_slice``: which ConversationState fields it may read/write

    The Planner and Reflection agents are structurally different from
    domain agents (§44) but still implement this same contract.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique agent name (e.g., 'planner', 'budget_agent')."""

    @property
    @abstractmethod
    def responsibility(self) -> str:
        """One-sentence description of what this agent does (§25)."""

    @property
    @abstractmethod
    def allowed_tools(self) -> list[str]:
        """Names of the tools this agent is permitted to invoke."""

    @property
    def tools(self) -> list[Tool]:
        """Return the agent's tool instances. Default implementation returns an empty list."""
        return []

    @property
    @abstractmethod
    def state_slice(self) -> StateSlice:
        """Declared read/write access to ConversationState fields (§53)."""
