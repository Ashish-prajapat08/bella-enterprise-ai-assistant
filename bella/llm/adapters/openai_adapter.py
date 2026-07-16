"""OpenAI provider adapter (§20, EG-1).

Translates between BELLA's ``LLMRequest``/``LLMResponse`` and the
OpenAI Chat Completions API via the ``openai`` Python SDK.

Error mapping:
- openai.RateLimitError     → LLMRateLimitError
- openai.AuthenticationError → LLMAuthenticationError
- openai.APITimeoutError    → LLMTimeoutError
- openai.APIStatusError (5xx) → LLMServerError
- Malformed response        → LLMResponseError
"""

from __future__ import annotations

import openai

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
    LLMMessage,
    LLMRequest,
    LLMResponse,
    TokenUsage,
)

_PROVIDER = "openai"

# Mapping from OpenAI finish reasons to our normalized enum
_FINISH_REASON_MAP: dict[str | None, FinishReason] = {
    "stop": FinishReason.STOP,
    "length": FinishReason.LENGTH,
    "content_filter": FinishReason.CONTENT_FILTER,
    "tool_calls": FinishReason.TOOL_CALLS,
    None: FinishReason.UNKNOWN,
}


class OpenAIAdapter(ProviderAdapter):
    """OpenAI Chat Completions adapter.

    Uses the ``openai`` Python SDK's async client. The API key and
    default model are injected at construction time (§33) — never
    read from environment variables within this module.
    """

    def __init__(self, api_key: str, default_model: str) -> None:
        self._client = openai.AsyncOpenAI(api_key=api_key)
        self._default_model = default_model

    @property
    def provider_name(self) -> str:
        """Return 'openai'."""
        return _PROVIDER

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a completion request to OpenAI and return the normalized response."""
        messages = [
            {"role": m.role.value, "content": m.content} for m in request.messages
        ]
        model = request.model or self._default_model

        try:
            response = await self._client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )
        except openai.RateLimitError as e:
            raise LLMRateLimitError(
                f"OpenAI rate limit exceeded: {e}",
                provider=_PROVIDER,
                status_code=429,
                original=e,
            ) from e
        except openai.AuthenticationError as e:
            raise LLMAuthenticationError(
                f"OpenAI authentication failed: {e}",
                provider=_PROVIDER,
                status_code=401,
                original=e,
            ) from e
        except openai.APITimeoutError as e:
            raise LLMTimeoutError(
                f"OpenAI request timed out: {e}",
                provider=_PROVIDER,
                original=e,
            ) from e
        except openai.APIStatusError as e:
            if e.status_code and e.status_code >= 500:
                raise LLMServerError(
                    f"OpenAI server error ({e.status_code}): {e}",
                    provider=_PROVIDER,
                    status_code=e.status_code,
                    original=e,
                ) from e
            raise LLMProviderError(
                f"OpenAI API error ({e.status_code}): {e}",
                provider=_PROVIDER,
                status_code=e.status_code,
                original=e,
            ) from e
        except openai.APIConnectionError as e:
            raise LLMTimeoutError(
                f"OpenAI connection error: {e}",
                provider=_PROVIDER,
                original=e,
            ) from e

        # Parse the response
        try:
            choice = response.choices[0]
            content = choice.message.content or ""
            finish_reason = _FINISH_REASON_MAP.get(
                choice.finish_reason, FinishReason.UNKNOWN
            )
            usage = TokenUsage(
                prompt_tokens=response.usage.prompt_tokens if response.usage else 0,
                completion_tokens=response.usage.completion_tokens if response.usage else 0,
                total_tokens=response.usage.total_tokens if response.usage else 0,
            )
            return LLMResponse(
                content=content,
                model=response.model,
                usage=usage,
                finish_reason=finish_reason,
                provider=_PROVIDER,
            )
        except (IndexError, AttributeError, KeyError) as e:
            raise LLMResponseError(
                f"Failed to parse OpenAI response: {e}",
                provider=_PROVIDER,
                raw_response=str(response),
            ) from e
