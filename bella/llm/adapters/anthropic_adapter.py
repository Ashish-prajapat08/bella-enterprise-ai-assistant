"""Anthropic provider adapter (§20, EG-1).

Translates between BELLA's ``LLMRequest``/``LLMResponse`` and the
Anthropic Messages API via raw ``httpx`` calls. The ``anthropic``
Python SDK is not used — httpx gives us full control over the HTTP
layer and avoids an additional dependency.

The Anthropic Messages API has a distinct shape:
- System messages are sent as a top-level ``system`` parameter, not
  as a message in the ``messages`` list.
- The ``max_tokens`` parameter is **required** (not optional like OpenAI).

Error mapping:
- HTTP 429           → LLMRateLimitError
- HTTP 401           → LLMAuthenticationError
- Timeout            → LLMTimeoutError
- HTTP 5xx           → LLMServerError
- Malformed response → LLMResponseError
"""

from __future__ import annotations

import httpx

from bella.llm.base import ProviderAdapter
from bella.llm.errors import (
    LLMAuthenticationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMResponseError,
    LLMServerError,
    LLMTimeoutError,
)
from bella.llm.models import (
    FinishReason,
    LLMRequest,
    LLMResponse,
    MessageRole,
    TokenUsage,
)

_PROVIDER = "anthropic"
_API_BASE = "https://api.anthropic.com/v1/messages"
_API_VERSION = "2023-06-01"

# Mapping from Anthropic stop reasons to our normalized enum
_FINISH_REASON_MAP: dict[str | None, FinishReason] = {
    "end_turn": FinishReason.STOP,
    "max_tokens": FinishReason.LENGTH,
    "stop_sequence": FinishReason.STOP,
    "tool_use": FinishReason.TOOL_CALLS,
    None: FinishReason.UNKNOWN,
}


class AnthropicAdapter(ProviderAdapter):
    """Anthropic Messages API adapter using raw httpx.

    The API key and default model are injected at construction
    time (§33) — never read from environment variables.
    """

    def __init__(
        self,
        api_key: str,
        default_model: str,
        *,
        timeout_sec: float = 60.0,
    ) -> None:
        self._api_key = api_key
        self._default_model = default_model
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_sec),
        )

    @property
    def provider_name(self) -> str:
        """Return 'anthropic'."""
        return _PROVIDER

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a completion request to Anthropic and return the normalized response."""
        # Anthropic requires system message as a top-level parameter
        system_content: str | None = None
        messages: list[dict] = []
        for msg in request.messages:
            if msg.role == MessageRole.SYSTEM:
                system_content = msg.content
            else:
                messages.append({"role": msg.role.value, "content": msg.content})

        model = request.model or self._default_model

        body: dict = {
            "model": model,
            "messages": messages,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
        }
        if system_content:
            body["system"] = system_content

        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": _API_VERSION,
            "content-type": "application/json",
        }

        try:
            response = await self._client.post(
                _API_BASE, json=body, headers=headers
            )
        except httpx.TimeoutException as e:
            raise LLMTimeoutError(
                f"Anthropic request timed out: {e}",
                provider=_PROVIDER,
                original=e,
            ) from e
        except httpx.ConnectError as e:
            raise LLMTimeoutError(
                f"Anthropic connection error: {e}",
                provider=_PROVIDER,
                original=e,
            ) from e

        # Map HTTP status codes to typed errors
        if response.status_code == 429:
            raise LLMRateLimitError(
                f"Anthropic rate limit exceeded: {response.text}",
                provider=_PROVIDER,
                status_code=429,
            )
        if response.status_code in (401, 403):
            raise LLMAuthenticationError(
                f"Anthropic authentication failed ({response.status_code}): {response.text}",
                provider=_PROVIDER,
                status_code=response.status_code,
            )
        if response.status_code >= 500:
            raise LLMServerError(
                f"Anthropic server error ({response.status_code}): {response.text}",
                provider=_PROVIDER,
                status_code=response.status_code,
            )
        if response.status_code != 200:
            raise LLMProviderError(
                f"Anthropic API error ({response.status_code}): {response.text}",
                provider=_PROVIDER,
                status_code=response.status_code,
            )

        # Parse the response
        try:
            data = response.json()
            # Anthropic returns content as a list of content blocks
            content_blocks = data["content"]
            text_parts = [
                block["text"]
                for block in content_blocks
                if block.get("type") == "text"
            ]
            content = "".join(text_parts)

            stop_reason = data.get("stop_reason")
            finish_reason = _FINISH_REASON_MAP.get(stop_reason, FinishReason.UNKNOWN)

            usage_data = data.get("usage", {})
            usage = TokenUsage(
                prompt_tokens=usage_data.get("input_tokens", 0),
                completion_tokens=usage_data.get("output_tokens", 0),
                total_tokens=(
                    usage_data.get("input_tokens", 0)
                    + usage_data.get("output_tokens", 0)
                ),
            )

            return LLMResponse(
                content=content,
                model=data.get("model", model),
                usage=usage,
                finish_reason=finish_reason,
                provider=_PROVIDER,
            )
        except (KeyError, TypeError, ValueError) as e:
            raise LLMResponseError(
                f"Failed to parse Anthropic response: {e}",
                provider=_PROVIDER,
                raw_response=response.text,
            ) from e

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._client.aclose()
