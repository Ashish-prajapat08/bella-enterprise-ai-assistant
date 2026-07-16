"""Retry strategy for LLM provider calls (§34).

Implements configurable exponential backoff with jitter. Only errors
classified as retriable (errors.is_retriable) trigger a retry — auth
failures and config errors fail immediately.

Configuration is read from BellaConfig:
- llm_max_retries: maximum number of retry attempts (§32)
- llm_retry_base_delay_sec: base delay in seconds for exponential backoff

The retry wrapper is applied by the composed LLMGateway (gateway.py),
not by individual adapters — adapters have no retry logic.
"""

from __future__ import annotations

import asyncio
import logging
import random

from bella.llm.errors import LLMError, is_retriable
from bella.llm.models import LLMRequest, LLMResponse

logger = logging.getLogger(__name__)


async def retry_with_backoff(
    func,
    request: LLMRequest,
    *,
    max_retries: int = 3,
    base_delay_sec: float = 1.0,
) -> LLMResponse:
    """Execute an async LLM call with exponential backoff on retriable errors.

    Backoff formula: ``base_delay * (2 ** attempt) + jitter``
    where jitter is uniformly random in [0, base_delay).

    Non-retriable errors (LLMAuthenticationError, LLMConfigurationError)
    are raised immediately without consuming retry budget.

    Args:
        func: An async callable ``(LLMRequest) -> LLMResponse``.
        request: The LLM request to send.
        max_retries: Maximum retry attempts (default from §32).
        base_delay_sec: Base delay in seconds for backoff.

    Returns:
        The successful ``LLMResponse``.

    Raises:
        LLMError: The last error encountered after all retries are exhausted,
            or immediately for non-retriable errors.
    """
    last_error: LLMError | None = None

    for attempt in range(max_retries):
        try:
            return await func(request)
        except LLMError as e:
            last_error = e

            if not is_retriable(e):
                logger.error(
                    "LLM call failed with non-retriable error (provider=%s): %s",
                    e.provider,
                    e,
                )
                raise

            if attempt < max_retries - 1:
                delay = base_delay_sec * (2 ** attempt) + random.uniform(
                    0, base_delay_sec
                )
                logger.warning(
                    "LLM call failed (attempt %d/%d, provider=%s): %s. "
                    "Retrying in %.2fs",
                    attempt + 1,
                    max_retries,
                    e.provider,
                    e,
                    delay,
                )
                await asyncio.sleep(delay)
            else:
                logger.error(
                    "LLM call failed after %d attempts (provider=%s): %s",
                    max_retries,
                    e.provider,
                    e,
                )

    # All retries exhausted — raise the last error
    assert last_error is not None  # noqa: S101 — guaranteed by loop
    raise last_error
