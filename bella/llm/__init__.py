"""LLM Gateway — provider-agnostic LLM abstraction layer (§20, EG-1).

This package ensures that every agent in the BELLA system talks to one
interface and one interface only — the LLMGateway. No agent ever imports
an OpenAI, Anthropic, or Groq SDK symbol directly.

Sub-modules:
- errors.py         — typed LLM error hierarchy
- models.py         — request/response value objects
- base.py           — LLMGateway interface + ProviderAdapter interface
- adapters/         — one concrete adapter per provider
- retry.py          — exponential backoff strategy (§34)
- gateway.py        — composed gateway with retry + timeout + error mapping
- fake.py           — FakeLLMGateway for zero-network unit tests (§58)
- factory.py        — builds the right gateway from BellaConfig (§33)
"""
