"""FakeLLMGateway for zero-network unit testing (§58, EG-4).

Provides a fully deterministic, scriptable LLM gateway that agents
can be tested against without any network calls. Supports:

- Scripted responses: provide a list of responses; they are returned
  in order, cycling when exhausted.
- Canned response: a single response returned for every call.
- Call recording: every request is recorded for assertion.
- Error injection: can be configured to raise specific errors.

Usage in tests::

    fake = FakeLLMGateway(responses=[
        LLMResponse(content="Hello!", model="fake", ...),
    ])
    container = Container.for_testing()
    # inject fake as the gateway
    response = await fake.complete(request)
    assert fake.call_count == 1
"""

from __future__ import annotations

from bella.llm.base import LLMGateway
from bella.llm.errors import LLMError
from bella.llm.models import (
    FinishReason,
    LLMRequest,
    LLMResponse,
    TokenUsage,
)


def _default_response(content: str = "This is a fake LLM response.") -> LLMResponse:
    """Create a minimal valid LLMResponse for testing."""
    return LLMResponse(
        content=content,
        model="fake-model",
        usage=TokenUsage(prompt_tokens=10, completion_tokens=20, total_tokens=30),
        finish_reason=FinishReason.STOP,
        provider="fake",
    )


class FakeLLMGateway(LLMGateway):
    """Deterministic, scriptable LLM gateway for unit tests (§58, EG-4).

    No network calls are ever made. Responses are either scripted
    (returned in order) or a single canned response.
    """

    def __init__(
        self,
        responses: list[LLMResponse] | None = None,
        *,
        error: LLMError | None = None,
    ) -> None:
        """Initialize the fake gateway.

        Args:
            responses: Ordered list of responses to return. Cycles when
                exhausted. If None, a default response is used.
            error: If set, every call raises this error instead of
                returning a response. Useful for testing error paths.
        """
        self._responses = responses or [_default_response()]
        self._error = error
        self._calls: list[LLMRequest] = []
        self._call_index = 0

    @property
    def provider_name(self) -> str:
        """Return 'fake'."""
        return "fake"

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Return the next scripted response, or raise the configured error."""
        self._calls.append(request)

        if self._error is not None:
            raise self._error

        response = self._responses[self._call_index % len(self._responses)]
        self._call_index += 1
        return response

    # ── Test inspection API ──────────────────────────────────────────

    @property
    def call_count(self) -> int:
        """Number of times complete() has been called."""
        return len(self._calls)

    @property
    def calls(self) -> list[LLMRequest]:
        """All requests received, in order."""
        return list(self._calls)

    @property
    def last_call(self) -> LLMRequest | None:
        """The most recent request, or None if never called."""
        return self._calls[-1] if self._calls else None

    def reset(self) -> None:
        """Clear call history and reset the response index."""
        self._calls.clear()
        self._call_index = 0
