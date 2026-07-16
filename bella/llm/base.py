"""Abstract interfaces for the LLM Gateway layer (§20, §33, EG-1).

Two interfaces are defined here:

1. **ProviderAdapter** — the contract a provider-specific SDK wrapper must
   implement. One adapter per provider (OpenAI, Anthropic, Groq, etc.).
   Adapters translate between ``LLMRequest``/``LLMResponse`` and the
   provider's native API.

2. **LLMGateway** — the contract that *every agent in the system* depends on.
   The gateway composes a ProviderAdapter with retry/timeout/error-mapping
   logic. Agents never construct adapters directly — they receive a gateway
   through dependency injection (§33).

Adding a new provider requires ONLY:
- A new ProviderAdapter implementation in ``bella/llm/adapters/``
- A new case in the factory (``bella/llm/factory.py``)
- Zero changes to any agent, engine, or existing adapter.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from bella.llm.models import LLMRequest, LLMResponse


class ProviderAdapter(ABC):
    """Contract for a provider-specific LLM SDK wrapper.

    Each adapter handles exactly one provider. Its only job is
    translating between BELLA's ``LLMRequest``/``LLMResponse``
    and the provider's native API. No retry, timeout, or error-mapping
    logic lives here — that belongs to the composed LLMGateway.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the canonical provider name (e.g., 'openai', 'anthropic')."""

    @abstractmethod
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a completion request and return the provider-agnostic response.

        Raises:
            LLMProviderError: On any provider-level failure (timeout, rate
                limit, auth, server error). The specific subclass indicates
                the failure category.
            LLMResponseError: If the provider's response cannot be parsed
                into an ``LLMResponse``.
        """


class LLMGateway(ABC):
    """Contract that every BELLA agent depends on for LLM access.

    The gateway wraps a ProviderAdapter with:
    - Retry logic with exponential backoff (§34)
    - Configurable timeouts (§60)
    - Error mapping to the typed hierarchy (errors.py)
    - Token usage tracking

    Agents call ``complete()`` and receive an ``LLMResponse`` or a
    strongly-typed ``LLMError`` — never a raw provider exception.
    """

    @abstractmethod
    async def complete(self, request: LLMRequest) -> LLMResponse:
        """Send a completion request through the full retry/error pipeline.

        Raises:
            LLMError: On any unrecoverable failure after retries are
                exhausted.
        """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the name of the underlying provider."""
