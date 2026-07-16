"""Unit tests for bella.llm — LLM Gateway layer (§58, EG-4).

All tests run with zero network calls. Provider adapters are tested
by mocking the underlying SDK clients. The composed gateway is tested
through the FakeLLMGateway and by injecting mock adapters.

Test coverage:
- LLM request/response model validation
- Error hierarchy and retriability classification
- Retry strategy (exponential backoff, non-retriable bypass)
- FakeLLMGateway (scripted responses, error injection, call recording)
- OpenAI adapter error mapping
- Anthropic adapter error mapping
- Composed gateway (config defaults, retry delegation)
- Factory (provider selection)
- Container integration (for_testing wires FakeLLMGateway)
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bella.llm.base import LLMGateway, ProviderAdapter
from bella.llm.errors import (
    LLMAuthenticationError,
    LLMConfigurationError,
    LLMError,
    LLMProviderError,
    LLMRateLimitError,
    LLMResponseError,
    LLMServerError,
    LLMTimeoutError,
    is_retriable,
)
from bella.llm.fake import FakeLLMGateway, _default_response
from bella.llm.gateway import ComposedLLMGateway
from bella.llm.models import (
    FinishReason,
    LLMMessage,
    LLMRequest,
    LLMResponse,
    MessageRole,
    TokenUsage,
)
from bella.llm.retry import retry_with_backoff


# ── Helpers ──────────────────────────────────────────────────────────────


def _make_request(**kwargs) -> LLMRequest:
    """Create a minimal LLMRequest for testing."""
    defaults = {
        "messages": [LLMMessage(role=MessageRole.USER, content="Hello")],
    }
    defaults.update(kwargs)
    return LLMRequest(**defaults)


def _make_response(**kwargs) -> LLMResponse:
    """Create a minimal LLMResponse for testing."""
    defaults = {
        "content": "Test response",
        "model": "test-model",
        "usage": TokenUsage(prompt_tokens=10, completion_tokens=20, total_tokens=30),
        "finish_reason": FinishReason.STOP,
        "provider": "test",
    }
    defaults.update(kwargs)
    return LLMResponse(**defaults)


# ══════════════════════════════════════════════════════════════════════════
# Request/Response Model Tests
# ══════════════════════════════════════════════════════════════════════════


class TestLLMMessage:
    """Verify LLMMessage model validation."""

    def test_valid_message(self) -> None:
        msg = LLMMessage(role=MessageRole.USER, content="Hello")
        assert msg.role == MessageRole.USER
        assert msg.content == "Hello"

    def test_all_roles(self) -> None:
        for role in MessageRole:
            msg = LLMMessage(role=role, content="test")
            assert msg.role == role


class TestLLMRequest:
    """Verify LLMRequest model validation."""

    def test_minimal_request(self) -> None:
        req = _make_request()
        assert len(req.messages) == 1
        assert req.model is None
        assert req.temperature == 0.7
        assert req.max_tokens == 4096

    def test_rejects_empty_messages(self) -> None:
        with pytest.raises(ValueError):
            LLMRequest(messages=[])

    def test_temperature_range(self) -> None:
        req = _make_request(temperature=0.0)
        assert req.temperature == 0.0
        req = _make_request(temperature=2.0)
        assert req.temperature == 2.0

    def test_rejects_negative_temperature(self) -> None:
        with pytest.raises(ValueError):
            _make_request(temperature=-0.1)

    def test_rejects_temperature_above_two(self) -> None:
        with pytest.raises(ValueError):
            _make_request(temperature=2.1)

    def test_max_tokens_must_be_positive(self) -> None:
        with pytest.raises(ValueError):
            _make_request(max_tokens=0)

    def test_model_override(self) -> None:
        req = _make_request(model="gpt-4o")
        assert req.model == "gpt-4o"


class TestLLMResponse:
    """Verify LLMResponse model."""

    def test_valid_response(self) -> None:
        resp = _make_response()
        assert resp.content == "Test response"
        assert resp.model == "test-model"
        assert resp.usage.total_tokens == 30
        assert resp.finish_reason == FinishReason.STOP

    def test_all_finish_reasons(self) -> None:
        expected = {"stop", "length", "content_filter", "tool_calls", "unknown"}
        actual = {r.value for r in FinishReason}
        assert actual == expected


class TestTokenUsage:
    """Verify TokenUsage model."""

    def test_valid_usage(self) -> None:
        usage = TokenUsage(prompt_tokens=50, completion_tokens=100, total_tokens=150)
        assert usage.prompt_tokens == 50
        assert usage.total_tokens == 150

    def test_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            TokenUsage(prompt_tokens=-1, completion_tokens=0, total_tokens=0)


# ══════════════════════════════════════════════════════════════════════════
# Error Hierarchy Tests
# ══════════════════════════════════════════════════════════════════════════


class TestErrorHierarchy:
    """Verify the typed error hierarchy and retriability classification."""

    def test_llm_error_is_base(self) -> None:
        e = LLMError("test", provider="openai")
        assert e.provider == "openai"
        assert str(e) == "test"

    def test_provider_error_carries_status_code(self) -> None:
        e = LLMProviderError("fail", provider="openai", status_code=500)
        assert e.status_code == 500
        assert isinstance(e, LLMError)

    def test_rate_limit_is_retriable(self) -> None:
        e = LLMRateLimitError("429", provider="openai", status_code=429)
        assert is_retriable(e) is True

    def test_timeout_is_retriable(self) -> None:
        e = LLMTimeoutError("timeout", provider="openai")
        assert is_retriable(e) is True

    def test_server_error_is_retriable(self) -> None:
        e = LLMServerError("500", provider="openai", status_code=500)
        assert is_retriable(e) is True

    def test_response_error_is_retriable(self) -> None:
        e = LLMResponseError("parse fail", provider="openai")
        assert is_retriable(e) is True

    def test_auth_error_is_not_retriable(self) -> None:
        e = LLMAuthenticationError("401", provider="openai", status_code=401)
        assert is_retriable(e) is False

    def test_config_error_is_not_retriable(self) -> None:
        e = LLMConfigurationError("bad config", provider="openai")
        assert is_retriable(e) is False

    def test_generic_provider_error_is_not_retriable(self) -> None:
        e = LLMProviderError("generic", provider="openai", status_code=400)
        assert is_retriable(e) is False

    def test_response_error_preserves_raw_response(self) -> None:
        e = LLMResponseError("fail", provider="test", raw_response='{"bad": true}')
        assert e.raw_response == '{"bad": true}'

    def test_provider_error_preserves_original(self) -> None:
        original = ValueError("inner")
        e = LLMProviderError("outer", provider="test", original=original)
        assert e.original is original


# ══════════════════════════════════════════════════════════════════════════
# Retry Strategy Tests
# ══════════════════════════════════════════════════════════════════════════


class TestRetryStrategy:
    """Verify exponential backoff retry logic (§34)."""

    @pytest.mark.asyncio
    async def test_succeeds_on_first_try(self) -> None:
        expected = _make_response(content="success")

        async def func(req: LLMRequest) -> LLMResponse:
            return expected

        result = await retry_with_backoff(func, _make_request(), max_retries=3)
        assert result.content == "success"

    @pytest.mark.asyncio
    async def test_retries_on_retriable_error_then_succeeds(self) -> None:
        call_count = 0

        async def func(req: LLMRequest) -> LLMResponse:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise LLMServerError("500", provider="test", status_code=500)
            return _make_response(content="recovered")

        result = await retry_with_backoff(
            func, _make_request(), max_retries=3, base_delay_sec=0.01
        )
        assert result.content == "recovered"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_raises_after_retries_exhausted(self) -> None:
        async def func(req: LLMRequest) -> LLMResponse:
            raise LLMRateLimitError("429", provider="test", status_code=429)

        with pytest.raises(LLMRateLimitError):
            await retry_with_backoff(
                func, _make_request(), max_retries=2, base_delay_sec=0.01
            )

    @pytest.mark.asyncio
    async def test_non_retriable_error_fails_immediately(self) -> None:
        call_count = 0

        async def func(req: LLMRequest) -> LLMResponse:
            nonlocal call_count
            call_count += 1
            raise LLMAuthenticationError("401", provider="test", status_code=401)

        with pytest.raises(LLMAuthenticationError):
            await retry_with_backoff(
                func, _make_request(), max_retries=5, base_delay_sec=0.01
            )
        assert call_count == 1  # No retries for non-retriable errors

    @pytest.mark.asyncio
    async def test_config_error_fails_immediately(self) -> None:
        call_count = 0

        async def func(req: LLMRequest) -> LLMResponse:
            nonlocal call_count
            call_count += 1
            raise LLMConfigurationError("bad config", provider="test")

        with pytest.raises(LLMConfigurationError):
            await retry_with_backoff(
                func, _make_request(), max_retries=5, base_delay_sec=0.01
            )
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_timeout_is_retried(self) -> None:
        call_count = 0

        async def func(req: LLMRequest) -> LLMResponse:
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise LLMTimeoutError("timeout", provider="test")
            return _make_response()

        result = await retry_with_backoff(
            func, _make_request(), max_retries=3, base_delay_sec=0.01
        )
        assert result is not None
        assert call_count == 2


# ══════════════════════════════════════════════════════════════════════════
# FakeLLMGateway Tests
# ══════════════════════════════════════════════════════════════════════════


class TestFakeLLMGateway:
    """Verify the deterministic test gateway (§58, EG-4)."""

    @pytest.mark.asyncio
    async def test_returns_default_response(self) -> None:
        fake = FakeLLMGateway()
        resp = await fake.complete(_make_request())
        assert resp.provider == "fake"
        assert resp.content == "This is a fake LLM response."

    @pytest.mark.asyncio
    async def test_returns_scripted_responses_in_order(self) -> None:
        r1 = _make_response(content="First")
        r2 = _make_response(content="Second")
        fake = FakeLLMGateway(responses=[r1, r2])

        resp1 = await fake.complete(_make_request())
        resp2 = await fake.complete(_make_request())
        assert resp1.content == "First"
        assert resp2.content == "Second"

    @pytest.mark.asyncio
    async def test_cycles_responses_when_exhausted(self) -> None:
        r1 = _make_response(content="Only")
        fake = FakeLLMGateway(responses=[r1])

        for _ in range(5):
            resp = await fake.complete(_make_request())
            assert resp.content == "Only"

    @pytest.mark.asyncio
    async def test_error_injection(self) -> None:
        error = LLMRateLimitError("429", provider="fake", status_code=429)
        fake = FakeLLMGateway(error=error)

        with pytest.raises(LLMRateLimitError):
            await fake.complete(_make_request())

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        fake = FakeLLMGateway()
        req = _make_request()
        await fake.complete(req)
        assert fake.call_count == 1
        assert fake.last_call is req

    @pytest.mark.asyncio
    async def test_reset_clears_state(self) -> None:
        fake = FakeLLMGateway()
        await fake.complete(_make_request())
        assert fake.call_count == 1

        fake.reset()
        assert fake.call_count == 0
        assert fake.last_call is None

    def test_provider_name(self) -> None:
        fake = FakeLLMGateway()
        assert fake.provider_name == "fake"

    def test_implements_gateway_interface(self) -> None:
        fake = FakeLLMGateway()
        assert isinstance(fake, LLMGateway)


# ══════════════════════════════════════════════════════════════════════════
# Composed Gateway Tests
# ══════════════════════════════════════════════════════════════════════════


class _MockAdapter(ProviderAdapter):
    """Minimal mock adapter for testing the composed gateway."""

    def __init__(self, response: LLMResponse | None = None) -> None:
        self._response = response or _make_response(provider="mock")
        self.calls: list[LLMRequest] = []

    @property
    def provider_name(self) -> str:
        return "mock"

    async def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls.append(request)
        return self._response


class TestComposedLLMGateway:
    """Verify the composed gateway's config defaults and retry delegation."""

    @pytest.mark.asyncio
    async def test_applies_default_model(self) -> None:
        adapter = _MockAdapter()
        gateway = ComposedLLMGateway(
            adapter=adapter, default_model="gpt-4.1", max_retries=1
        )
        req = _make_request(model=None)
        await gateway.complete(req)

        # The adapter should have received a request with the default model
        assert adapter.calls[0].model == "gpt-4.1"

    @pytest.mark.asyncio
    async def test_respects_model_override(self) -> None:
        adapter = _MockAdapter()
        gateway = ComposedLLMGateway(
            adapter=adapter, default_model="gpt-4.1", max_retries=1
        )
        req = _make_request(model="gpt-4o")
        await gateway.complete(req)

        assert adapter.calls[0].model == "gpt-4o"

    @pytest.mark.asyncio
    async def test_enforces_max_tokens_ceiling(self) -> None:
        adapter = _MockAdapter()
        gateway = ComposedLLMGateway(
            adapter=adapter,
            default_model="test",
            max_tokens_per_turn=1024,
            max_retries=1,
        )
        req = _make_request(max_tokens=8192)
        await gateway.complete(req)

        assert adapter.calls[0].max_tokens == 1024

    @pytest.mark.asyncio
    async def test_preserves_smaller_max_tokens(self) -> None:
        adapter = _MockAdapter()
        gateway = ComposedLLMGateway(
            adapter=adapter,
            default_model="test",
            max_tokens_per_turn=4096,
            max_retries=1,
        )
        req = _make_request(max_tokens=512)
        await gateway.complete(req)

        assert adapter.calls[0].max_tokens == 512

    @pytest.mark.asyncio
    async def test_returns_adapter_response(self) -> None:
        expected = _make_response(content="adapter says hi", provider="mock")
        adapter = _MockAdapter(response=expected)
        gateway = ComposedLLMGateway(
            adapter=adapter, default_model="test", max_retries=1
        )

        resp = await gateway.complete(_make_request())
        assert resp.content == "adapter says hi"
        assert resp.provider == "mock"

    def test_provider_name_delegates(self) -> None:
        adapter = _MockAdapter()
        gateway = ComposedLLMGateway(
            adapter=adapter, default_model="test", max_retries=1
        )
        assert gateway.provider_name == "mock"


# ══════════════════════════════════════════════════════════════════════════
# OpenAI Adapter Error Mapping Tests
# ══════════════════════════════════════════════════════════════════════════


class TestOpenAIAdapterErrorMapping:
    """Verify OpenAI SDK exceptions are mapped to typed LLM errors.

    These tests mock the OpenAI client — no real API calls.
    """

    @pytest.mark.asyncio
    async def test_rate_limit_error(self) -> None:
        from bella.llm.adapters.openai_adapter import OpenAIAdapter

        adapter = OpenAIAdapter(api_key="fake-key", default_model="gpt-4.1")
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {}

        import openai

        adapter._client = MagicMock()
        adapter._client.chat = MagicMock()
        adapter._client.chat.completions = MagicMock()
        adapter._client.chat.completions.create = AsyncMock(
            side_effect=openai.RateLimitError(
                message="Rate limit exceeded",
                response=mock_response,
                body=None,
            )
        )

        with pytest.raises(LLMRateLimitError) as exc_info:
            await adapter.complete(_make_request())
        assert exc_info.value.provider == "openai"

    @pytest.mark.asyncio
    async def test_auth_error(self) -> None:
        from bella.llm.adapters.openai_adapter import OpenAIAdapter

        adapter = OpenAIAdapter(api_key="bad-key", default_model="gpt-4.1")
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.headers = {}

        import openai

        adapter._client = MagicMock()
        adapter._client.chat = MagicMock()
        adapter._client.chat.completions = MagicMock()
        adapter._client.chat.completions.create = AsyncMock(
            side_effect=openai.AuthenticationError(
                message="Invalid API key",
                response=mock_response,
                body=None,
            )
        )

        with pytest.raises(LLMAuthenticationError) as exc_info:
            await adapter.complete(_make_request())
        assert exc_info.value.provider == "openai"

    @pytest.mark.asyncio
    async def test_timeout_error(self) -> None:
        from bella.llm.adapters.openai_adapter import OpenAIAdapter

        adapter = OpenAIAdapter(api_key="key", default_model="gpt-4.1")

        import openai

        adapter._client = MagicMock()
        adapter._client.chat = MagicMock()
        adapter._client.chat.completions = MagicMock()
        adapter._client.chat.completions.create = AsyncMock(
            side_effect=openai.APITimeoutError(request=MagicMock())
        )

        with pytest.raises(LLMTimeoutError) as exc_info:
            await adapter.complete(_make_request())
        assert exc_info.value.provider == "openai"

    @pytest.mark.asyncio
    async def test_server_error(self) -> None:
        from bella.llm.adapters.openai_adapter import OpenAIAdapter

        adapter = OpenAIAdapter(api_key="key", default_model="gpt-4.1")
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.headers = {}

        import openai

        adapter._client = MagicMock()
        adapter._client.chat = MagicMock()
        adapter._client.chat.completions = MagicMock()
        adapter._client.chat.completions.create = AsyncMock(
            side_effect=openai.InternalServerError(
                message="Server error",
                response=mock_response,
                body=None,
            )
        )

        with pytest.raises(LLMServerError) as exc_info:
            await adapter.complete(_make_request())
        assert exc_info.value.status_code == 500

    @pytest.mark.asyncio
    async def test_successful_response_parsing(self) -> None:
        from bella.llm.adapters.openai_adapter import OpenAIAdapter

        adapter = OpenAIAdapter(api_key="key", default_model="gpt-4.1")

        # Build a mock response matching OpenAI's structure
        mock_choice = MagicMock()
        mock_choice.message.content = "Hello from OpenAI!"
        mock_choice.finish_reason = "stop"

        mock_usage = MagicMock()
        mock_usage.prompt_tokens = 15
        mock_usage.completion_tokens = 5
        mock_usage.total_tokens = 20

        mock_completion = MagicMock()
        mock_completion.choices = [mock_choice]
        mock_completion.model = "gpt-4.1"
        mock_completion.usage = mock_usage

        adapter._client = MagicMock()
        adapter._client.chat = MagicMock()
        adapter._client.chat.completions = MagicMock()
        adapter._client.chat.completions.create = AsyncMock(
            return_value=mock_completion
        )

        resp = await adapter.complete(_make_request())
        assert resp.content == "Hello from OpenAI!"
        assert resp.model == "gpt-4.1"
        assert resp.usage.total_tokens == 20
        assert resp.finish_reason == FinishReason.STOP
        assert resp.provider == "openai"


# ══════════════════════════════════════════════════════════════════════════
# Anthropic Adapter Error Mapping Tests
# ══════════════════════════════════════════════════════════════════════════


class TestAnthropicAdapterErrorMapping:
    """Verify Anthropic httpx responses are mapped to typed LLM errors.

    These tests mock the httpx client — no real API calls.
    """

    @pytest.mark.asyncio
    async def test_rate_limit_error(self) -> None:
        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter

        adapter = AnthropicAdapter(
            api_key="fake-key", default_model="claude-sonnet-4-20250514"
        )
        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.text = "Rate limit exceeded"

        adapter._client = MagicMock()
        adapter._client.post = AsyncMock(return_value=mock_response)

        with pytest.raises(LLMRateLimitError):
            await adapter.complete(_make_request())

    @pytest.mark.asyncio
    async def test_auth_error(self) -> None:
        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter

        adapter = AnthropicAdapter(
            api_key="bad-key", default_model="claude-sonnet-4-20250514"
        )
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "Unauthorized"

        adapter._client = MagicMock()
        adapter._client.post = AsyncMock(return_value=mock_response)

        with pytest.raises(LLMAuthenticationError):
            await adapter.complete(_make_request())

    @pytest.mark.asyncio
    async def test_server_error(self) -> None:
        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter

        adapter = AnthropicAdapter(
            api_key="key", default_model="claude-sonnet-4-20250514"
        )
        mock_response = MagicMock()
        mock_response.status_code = 503
        mock_response.text = "Service Unavailable"

        adapter._client = MagicMock()
        adapter._client.post = AsyncMock(return_value=mock_response)

        with pytest.raises(LLMServerError) as exc_info:
            await adapter.complete(_make_request())
        assert exc_info.value.status_code == 503

    @pytest.mark.asyncio
    async def test_timeout_error(self) -> None:
        import httpx

        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter

        adapter = AnthropicAdapter(
            api_key="key", default_model="claude-sonnet-4-20250514"
        )
        adapter._client = MagicMock()
        adapter._client.post = AsyncMock(
            side_effect=httpx.ReadTimeout("timed out")
        )

        with pytest.raises(LLMTimeoutError):
            await adapter.complete(_make_request())

    @pytest.mark.asyncio
    async def test_successful_response_parsing(self) -> None:
        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter

        adapter = AnthropicAdapter(
            api_key="key", default_model="claude-sonnet-4-20250514"
        )

        # Build a mock response matching Anthropic's Messages API shape
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "content": [{"type": "text", "text": "Hello from Anthropic!"}],
            "model": "claude-sonnet-4-20250514",
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 12, "output_tokens": 8},
        }

        adapter._client = MagicMock()
        adapter._client.post = AsyncMock(return_value=mock_response)

        resp = await adapter.complete(_make_request())
        assert resp.content == "Hello from Anthropic!"
        assert resp.model == "claude-sonnet-4-20250514"
        assert resp.usage.prompt_tokens == 12
        assert resp.usage.completion_tokens == 8
        assert resp.usage.total_tokens == 20
        assert resp.finish_reason == FinishReason.STOP
        assert resp.provider == "anthropic"

    @pytest.mark.asyncio
    async def test_system_message_sent_as_top_level_parameter(self) -> None:
        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter

        adapter = AnthropicAdapter(
            api_key="key", default_model="claude-sonnet-4-20250514"
        )

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "content": [{"type": "text", "text": "Response"}],
            "model": "claude-sonnet-4-20250514",
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 5},
        }

        captured_kwargs = {}

        async def capture_post(url, **kwargs):
            captured_kwargs.update(kwargs)
            return mock_response

        adapter._client = MagicMock()
        adapter._client.post = capture_post

        req = LLMRequest(
            messages=[
                LLMMessage(role=MessageRole.SYSTEM, content="You are a helpful assistant."),
                LLMMessage(role=MessageRole.USER, content="Hello"),
            ]
        )
        await adapter.complete(req)

        # System message should be top-level, not in the messages list
        body = captured_kwargs["json"]
        assert body["system"] == "You are a helpful assistant."
        assert len(body["messages"]) == 1
        assert body["messages"][0]["role"] == "user"

    @pytest.mark.asyncio
    async def test_malformed_response_raises_response_error(self) -> None:
        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter

        adapter = AnthropicAdapter(
            api_key="key", default_model="claude-sonnet-4-20250514"
        )
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"bad": "shape"}
        mock_response.text = '{"bad": "shape"}'

        adapter._client = MagicMock()
        adapter._client.post = AsyncMock(return_value=mock_response)

        with pytest.raises(LLMResponseError):
            await adapter.complete(_make_request())


# ══════════════════════════════════════════════════════════════════════════
# Factory Tests
# ══════════════════════════════════════════════════════════════════════════


class TestGatewayFactory:
    """Verify the factory builds correct adapters from config."""

    def test_unsupported_provider_raises_config_error(self) -> None:
        from bella.llm.factory import _build_adapter

        config = MagicMock()
        config.llm_provider = MagicMock()
        config.llm_provider.value = "unsupported"
        config.require_api_key.return_value = "key"
        config.llm_model = "model"

        # Make the provider not match any known enum value
        config.llm_provider.__eq__ = lambda self, other: False

        with pytest.raises(LLMConfigurationError):
            _build_adapter(config)

    def test_openai_adapter_construction(self) -> None:
        from bella.config import LLMProvider
        from bella.llm.adapters.openai_adapter import OpenAIAdapter
        from bella.llm.factory import _build_adapter

        config = MagicMock()
        config.llm_provider = LLMProvider.OPENAI
        config.require_api_key.return_value = "test-key"
        config.llm_model = "gpt-4.1"

        adapter = _build_adapter(config)
        assert isinstance(adapter, OpenAIAdapter)
        assert adapter.provider_name == "openai"

    def test_anthropic_adapter_construction(self) -> None:
        from bella.config import LLMProvider
        from bella.llm.adapters.anthropic_adapter import AnthropicAdapter
        from bella.llm.factory import _build_adapter

        config = MagicMock()
        config.llm_provider = LLMProvider.ANTHROPIC
        config.require_api_key.return_value = "test-key"
        config.llm_model = "claude-sonnet-4-20250514"

        adapter = _build_adapter(config)
        assert isinstance(adapter, AnthropicAdapter)
        assert adapter.provider_name == "anthropic"

    def test_build_gateway_returns_composed_gateway(self) -> None:
        from bella.config import LLMProvider
        from bella.llm.factory import build_gateway

        config = MagicMock()
        config.llm_provider = LLMProvider.OPENAI
        config.require_api_key.return_value = "test-key"
        config.llm_model = "gpt-4.1"
        config.max_tokens_per_turn = 4096
        config.llm_max_retries = 3
        config.llm_retry_base_delay_sec = 1.0

        gateway = build_gateway(config)
        assert isinstance(gateway, ComposedLLMGateway)
        assert gateway.provider_name == "openai"


# ══════════════════════════════════════════════════════════════════════════
# Container Integration Tests
# ══════════════════════════════════════════════════════════════════════════


class TestContainerLLMIntegration:
    """Verify the Container wires the LLM Gateway correctly."""

    def test_for_testing_provides_fake_gateway(self) -> None:
        from bella.container import Container

        container = Container.for_testing()
        assert isinstance(container.llm_gateway, FakeLLMGateway)
        container.close()

    @pytest.mark.asyncio
    async def test_for_testing_gateway_is_functional(self) -> None:
        from bella.container import Container

        container = Container.for_testing()
        resp = await container.llm_gateway.complete(_make_request())
        assert resp.provider == "fake"
        container.close()

    def test_gateway_setter_allows_injection(self) -> None:
        from bella.container import Container

        container = Container.for_testing()
        custom = FakeLLMGateway(
            responses=[_make_response(content="custom")]
        )
        container.llm_gateway = custom
        assert container.llm_gateway is custom
        container.close()

    def test_module1_tests_still_pass_with_updated_container(self) -> None:
        """Regression: Container.for_testing() still provides config and DB."""
        from bella.container import Container

        container = Container.for_testing()
        assert container.config is not None
        assert container.db_connection is not None
        assert container.session_store is not None
        container.close()
