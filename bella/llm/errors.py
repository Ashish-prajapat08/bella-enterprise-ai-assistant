"""Typed error hierarchy for LLM Gateway operations (§34).

Every error that can originate from an LLM provider call is mapped to a
specific, strongly-typed exception class. This ensures:

1. Layer-2 error handling (§34) can distinguish retriable from fatal errors.
2. No bare ``except:`` anywhere — every handler catches by specific type.
3. The retry strategy (retry.py) knows exactly which errors to retry on.
4. Error context (provider, status code, original exception) is always
   preserved for observability (§36).

Hierarchy:
    LLMError                         # base for all LLM-related errors
    ├── LLMProviderError             # errors originating from the provider
    │   ├── LLMRateLimitError        # 429 — retriable with backoff
    │   ├── LLMAuthenticationError   # 401/403 — not retriable
    │   ├── LLMTimeoutError          # request/connection timeout — retriable
    │   └── LLMServerError           # 5xx — retriable
    ├── LLMResponseError             # malformed/unparseable response — retriable
    └── LLMConfigurationError        # bad config (missing key, bad model) — not retriable
"""

from __future__ import annotations


class LLMError(Exception):
    """Base class for all LLM Gateway errors."""

    def __init__(self, message: str, *, provider: str = "unknown") -> None:
        self.provider = provider
        super().__init__(message)


class LLMProviderError(LLMError):
    """An error originating from the LLM provider's API.

    Carries the HTTP status code (when available) for error-class
    determination by the retry strategy.
    """

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        status_code: int | None = None,
        original: Exception | None = None,
    ) -> None:
        self.status_code = status_code
        self.original = original
        super().__init__(message, provider=provider)


class LLMRateLimitError(LLMProviderError):
    """HTTP 429 — rate limit exceeded. Always retriable with backoff."""


class LLMAuthenticationError(LLMProviderError):
    """HTTP 401/403 — bad or missing credentials. Never retriable."""


class LLMTimeoutError(LLMProviderError):
    """Request or connection timeout. Retriable."""


class LLMServerError(LLMProviderError):
    """HTTP 5xx — provider-side error. Retriable."""


class LLMResponseError(LLMError):
    """The provider returned a response that could not be parsed.

    This includes malformed JSON, missing required fields, or unexpected
    finish reasons. Retriable — the provider may return a valid response
    on the next attempt.
    """

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        raw_response: str | None = None,
    ) -> None:
        self.raw_response = raw_response
        super().__init__(message, provider=provider)


class LLMConfigurationError(LLMError):
    """Invalid configuration (missing API key, unsupported model, etc.).

    Not retriable — requires human intervention to fix.
    """


# ── Retriability classification ──────────────────────────────────────────


def is_retriable(error: LLMError) -> bool:
    """Determine whether an LLM error is safe to retry.

    Retriable: rate limits, timeouts, server errors, malformed responses.
    Not retriable: authentication failures, configuration errors.
    """
    return isinstance(
        error,
        (LLMRateLimitError, LLMTimeoutError, LLMServerError, LLMResponseError),
    )
