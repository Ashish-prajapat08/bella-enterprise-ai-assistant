"""Composed LLM Gateway implementation (§20, §34, EG-1).

This is the concrete gateway that agents receive through dependency
injection. It wraps a ProviderAdapter with:

1. Retry logic with exponential backoff (§34, retry.py)
2. Default model resolution from config (§32)
3. Max-tokens ceiling from config (§60)
4. Structured logging at every call boundary (§35)

The gateway is provider-agnostic — it delegates all provider-specific
logic to the injected adapter. Swapping providers means swapping the
adapter, never the gateway.
"""

from __future__ import annotations

import logging

from bella.llm.base import LLMGateway, ProviderAdapter
from bella.llm.models import LLMRequest, LLMResponse
from bella.llm.retry import retry_with_backoff

logger = logging.getLogger(__name__)


class ComposedLLMGateway(LLMGateway):
    """Production LLM Gateway — wraps an adapter with retry and config defaults.

    Construction is done by the factory (factory.py) or Container (§33).
    Agents never construct this directly.
    """

    def __init__(
        self,
        adapter: ProviderAdapter,
        *,
        default_model: str,
        max_tokens_per_turn: int = 4096,
        max_retries: int = 3,
        retry_base_delay_sec: float = 1.0,
    ) -> None:
        self._adapter = adapter
        self._default_model = default_model
        self._max_tokens_per_turn = max_tokens_per_turn
        self._max_retries = max_retries
        self._retry_base_delay_sec = retry_base_delay_sec

    @property
    def provider_name(self) -> str:
        """Return the underlying adapter's provider name."""
        return self._adapter.provider_name

    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a completion request through the full retry/error pipeline.

        Applies config defaults for model and max_tokens before delegating
        to the adapter. Retries retriable errors with exponential backoff.
        """
        # Apply config defaults
        effective_model = request.model or self._default_model
        effective_max_tokens = min(request.max_tokens, self._max_tokens_per_turn)

        resolved_request = LLMRequest(
            messages=request.messages,
            model=effective_model,
            temperature=request.temperature,
            max_tokens=effective_max_tokens,
        )

        logger.info(
            "LLM Gateway: sending request (provider=%s, model=%s, "
            "max_tokens=%d, msg_count=%d)",
            self._adapter.provider_name,
            effective_model,
            effective_max_tokens,
            len(request.messages),
        )

        response = await retry_with_backoff(
            self._adapter.complete,
            resolved_request,
            max_retries=self._max_retries,
            base_delay_sec=self._retry_base_delay_sec,
        )

        logger.info(
            "LLM Gateway: received response (provider=%s, model=%s, "
            "tokens=%d, finish=%s)",
            response.provider,
            response.model,
            response.usage.total_tokens,
            response.finish_reason.value,
        )

        return response
