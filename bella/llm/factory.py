"""LLM Gateway factory — builds the right gateway from BellaConfig (§33).

This is the single construction point for LLM gateways. Adding a new
provider requires only:
1. A new adapter in ``bella/llm/adapters/``
2. A new case in ``_build_adapter()`` below

No existing adapter, agent, or engine changes — Open/Closed principle
applied to provider integration.
"""

from __future__ import annotations

from bella.config import BellaConfig, LLMProvider
from bella.llm.adapters.anthropic_adapter import AnthropicAdapter
from bella.llm.adapters.openai_adapter import OpenAIAdapter
from bella.llm.base import LLMGateway, ProviderAdapter
from bella.llm.errors import LLMConfigurationError
from bella.llm.gateway import ComposedLLMGateway


def _build_adapter(config: BellaConfig) -> ProviderAdapter:
    """Construct the provider-specific adapter from config.

    Raises:
        LLMConfigurationError: If the provider is not supported or
            the API key is missing.
    """
    api_key = config.require_api_key()

    if config.llm_provider == LLMProvider.OPENAI:
        return OpenAIAdapter(
            api_key=api_key,
            default_model=config.llm_model,
        )
    if config.llm_provider == LLMProvider.ANTHROPIC:
        return AnthropicAdapter(
            api_key=api_key,
            default_model=config.llm_model,
        )
    # Groq uses an OpenAI-compatible API — reuse OpenAIAdapter with a
    # custom base URL. Deferred to a dedicated GroqAdapter in a later
    # module if Groq-specific behavior diverges.
    if config.llm_provider == LLMProvider.GROQ:
        # Groq SDK is available but uses the same OpenAI-compatible
        # chat completions interface. For v1, use OpenAIAdapter with
        # the Groq base URL as a pragmatic adapter.
        import openai

        client = openai.AsyncOpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
        )
        adapter = OpenAIAdapter(
            api_key=api_key,
            default_model=config.llm_model,
        )
        # Override the internal client to point to Groq
        adapter._client = client  # noqa: SLF001 — factory-level wiring
        return adapter

    raise LLMConfigurationError(
        f"Unsupported LLM provider: {config.llm_provider.value}",
        provider=config.llm_provider.value,
    )


def build_gateway(config: BellaConfig) -> LLMGateway:
    """Build a fully composed LLM Gateway from configuration.

    This is the primary entry point called by the Container (§33).
    Returns a gateway with retry logic, config defaults, and the
    correct provider adapter wired in.
    """
    adapter = _build_adapter(config)

    return ComposedLLMGateway(
        adapter=adapter,
        default_model=config.llm_model,
        max_tokens_per_turn=config.max_tokens_per_turn,
        max_retries=config.llm_max_retries,
        retry_base_delay_sec=config.llm_retry_base_delay_sec,
    )
