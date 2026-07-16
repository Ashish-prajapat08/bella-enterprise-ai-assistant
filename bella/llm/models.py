"""Request and response value objects for the LLM Gateway (§28, §30).

These models define the provider-agnostic contract that every adapter
translates to and from. No agent ever sees an OpenAI ``ChatCompletion``
or an Anthropic ``Message`` — they see ``LLMResponse`` only.

All models are immutable Pydantic objects with full type validation.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class MessageRole(str, Enum):
    """Standard message roles for LLM conversations."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class LLMMessage(BaseModel):
    """A single message in a conversation sent to or received from an LLM."""

    role: MessageRole
    content: str


class LLMRequest(BaseModel):
    """Provider-agnostic request to the LLM Gateway.

    The ``model`` field is optional — when omitted, the gateway uses
    the default model from BellaConfig.llm_model (§32).
    """

    messages: list[LLMMessage] = Field(
        min_length=1,
        description="The conversation messages to send to the LLM",
    )
    model: Optional[str] = Field(
        default=None,
        description="Model override. Uses config default when None.",
    )
    temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=2.0,
        description="Sampling temperature",
    )
    max_tokens: int = Field(
        default=4096,
        gt=0,
        description="Maximum tokens in the completion",
    )


class TokenUsage(BaseModel):
    """Token consumption for a single LLM call.

    Used for cost tracking and per-turn token ceiling enforcement (§60).
    """

    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


class FinishReason(str, Enum):
    """Normalized completion finish reasons across providers."""

    STOP = "stop"
    LENGTH = "length"
    CONTENT_FILTER = "content_filter"
    TOOL_CALLS = "tool_calls"
    UNKNOWN = "unknown"


class LLMResponse(BaseModel):
    """Provider-agnostic response from the LLM Gateway.

    Every adapter translates its provider-specific response into this
    single shape. Agents never see provider-specific response objects.
    """

    content: str = Field(description="The LLM's text response")
    model: str = Field(description="The model that generated the response")
    usage: TokenUsage = Field(description="Token consumption metrics")
    finish_reason: FinishReason = Field(
        default=FinishReason.STOP,
        description="Why the model stopped generating",
    )
    provider: str = Field(
        default="unknown",
        description="Which provider served this response",
    )
