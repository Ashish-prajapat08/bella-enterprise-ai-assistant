"""Unit tests for bella.config and bella.container (§58).

Validates:
- All configuration defaults match §32
- Pydantic validation rejects invalid values
- Constructor overrides take precedence (§31, layer 4)
- API key resolution from provider-specific env vars (§32)
- Container factory methods work correctly (§33)
"""

import pytest

from bella.config import BellaConfig, LLMProvider, LogLevel, _PROVIDER_KEY_ENV_VARS
from bella.container import Container


# ── Default Values (§32) ─────────────────────────────────────────────────


class TestBellaConfigDefaults:
    """Verify that all configuration defaults match the Engineering Spec §32."""

    def test_default_llm_provider_is_openai(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.llm_provider == LLMProvider.OPENAI

    def test_default_llm_model_is_gpt41(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.llm_model == "gpt-4.1"

    def test_default_db_url(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.db_url == "sqlite:///./bella.db"

    def test_default_vector_store_path(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.vector_store_path == "./data/chroma"

    def test_default_eval_threshold_is_080(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.eval_threshold == 0.80

    def test_default_vendor_confidence_floor_is_060(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.vendor_confidence_floor == 0.60

    def test_default_log_level_is_info(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.log_level == LogLevel.INFO

    def test_default_enable_reflection_is_true(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.enable_reflection is True

    def test_default_session_idle_timeout_is_30(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.session_idle_timeout_min == 30

    def test_default_admin_api_key_is_none(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.admin_api_key is None

    def test_default_llm_max_retries_is_3(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.llm_max_retries == 3

    def test_default_llm_retry_base_delay_is_1(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.llm_retry_base_delay_sec == 1.0

    def test_default_max_tokens_per_turn_is_4096(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.max_tokens_per_turn == 4096

    def test_default_llm_api_key_is_empty(self) -> None:
        config = BellaConfig(_env_file=None)
        assert config.llm_api_key == ""


# ── Validation ───────────────────────────────────────────────────────────


class TestBellaConfigValidation:
    """Verify that Pydantic validation rejects out-of-range or invalid values."""

    def test_eval_threshold_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, eval_threshold=-0.1)

    def test_eval_threshold_rejects_above_one(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, eval_threshold=1.5)

    def test_eval_threshold_accepts_boundary_zero(self) -> None:
        config = BellaConfig(_env_file=None, eval_threshold=0.0)
        assert config.eval_threshold == 0.0

    def test_eval_threshold_accepts_boundary_one(self) -> None:
        config = BellaConfig(_env_file=None, eval_threshold=1.0)
        assert config.eval_threshold == 1.0

    def test_vendor_confidence_floor_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, vendor_confidence_floor=-0.5)

    def test_vendor_confidence_floor_rejects_above_one(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, vendor_confidence_floor=1.1)

    def test_session_timeout_rejects_zero(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, session_idle_timeout_min=0)

    def test_session_timeout_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, session_idle_timeout_min=-5)

    def test_llm_max_retries_rejects_zero(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, llm_max_retries=0)

    def test_max_tokens_rejects_zero(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, max_tokens_per_turn=0)

    def test_retry_delay_rejects_zero(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, llm_retry_base_delay_sec=0.0)

    def test_invalid_llm_provider_rejected(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, llm_provider="invalid_provider")

    def test_invalid_log_level_rejected(self) -> None:
        with pytest.raises(ValueError):
            BellaConfig(_env_file=None, log_level="VERBOSE")


# ── Constructor Overrides (§31, Layer 4) ──────────────────────────────────


class TestBellaConfigOverrides:
    """Verify that constructor kwargs override all lower precedence layers."""

    def test_override_llm_provider(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="anthropic")
        assert config.llm_provider == LLMProvider.ANTHROPIC

    def test_override_llm_model(self) -> None:
        config = BellaConfig(_env_file=None, llm_model="claude-sonnet-4-20250514")
        assert config.llm_model == "claude-sonnet-4-20250514"

    def test_override_eval_threshold(self) -> None:
        config = BellaConfig(_env_file=None, eval_threshold=0.95)
        assert config.eval_threshold == 0.95

    def test_override_log_level(self) -> None:
        config = BellaConfig(_env_file=None, log_level="DEBUG")
        assert config.log_level == LogLevel.DEBUG

    def test_override_enable_reflection(self) -> None:
        config = BellaConfig(_env_file=None, enable_reflection=False)
        assert config.enable_reflection is False

    def test_override_session_timeout(self) -> None:
        config = BellaConfig(_env_file=None, session_idle_timeout_min=60)
        assert config.session_idle_timeout_min == 60

    def test_override_db_url(self) -> None:
        config = BellaConfig(_env_file=None, db_url="sqlite:///./test.db")
        assert config.db_url == "sqlite:///./test.db"


# ── Environment Variable Loading ─────────────────────────────────────────


class TestBellaConfigEnvVars:
    """Verify that BELLA_-prefixed env vars are loaded correctly (§32)."""

    def test_reads_bella_llm_provider_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BELLA_LLM_PROVIDER", "groq")
        config = BellaConfig(_env_file=None)
        assert config.llm_provider == LLMProvider.GROQ

    def test_reads_bella_llm_model_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BELLA_LLM_MODEL", "llama-3.3-70b")
        config = BellaConfig(_env_file=None)
        assert config.llm_model == "llama-3.3-70b"

    def test_reads_bella_eval_threshold_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BELLA_EVAL_THRESHOLD", "0.90")
        config = BellaConfig(_env_file=None)
        assert config.eval_threshold == 0.90

    def test_reads_bella_log_level_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BELLA_LOG_LEVEL", "DEBUG")
        config = BellaConfig(_env_file=None)
        assert config.log_level == LogLevel.DEBUG

    def test_reads_bella_enable_reflection_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BELLA_ENABLE_REFLECTION", "false")
        config = BellaConfig(_env_file=None)
        assert config.enable_reflection is False


# ── API Key Resolution (§32) ─────────────────────────────────────────────


class TestApiKeyResolution:
    """Verify API key resolution from provider-specific env vars (§32).

    API keys use their canonical, non-BELLA-prefixed names:
    OPENAI_API_KEY, ANTHROPIC_API_KEY, GROQ_API_KEY.
    """

    def test_resolves_openai_key_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-key")
        config = BellaConfig(_env_file=None, llm_provider="openai")
        assert config.llm_api_key == "sk-test-openai-key"

    def test_resolves_anthropic_key_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-key")
        config = BellaConfig(_env_file=None, llm_provider="anthropic")
        assert config.llm_api_key == "sk-ant-test-key"

    def test_resolves_groq_key_from_env(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GROQ_API_KEY", "gsk-test-groq-key")
        config = BellaConfig(_env_file=None, llm_provider="groq")
        assert config.llm_api_key == "gsk-test-groq-key"

    def test_explicit_key_overrides_env_var(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("OPENAI_API_KEY", "sk-from-env")
        config = BellaConfig(
            _env_file=None, llm_provider="openai", llm_api_key="sk-explicit"
        )
        assert config.llm_api_key == "sk-explicit"

    def test_api_key_empty_when_env_var_absent(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="openai")
        assert config.llm_api_key == ""

    def test_require_api_key_returns_key_when_present(self) -> None:
        config = BellaConfig(_env_file=None, llm_api_key="sk-present")
        assert config.require_api_key() == "sk-present"

    def test_require_api_key_raises_when_absent(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="openai")
        with pytest.raises(ValueError, match="OPENAI_API_KEY"):
            config.require_api_key()

    def test_require_api_key_error_names_correct_env_var_for_anthropic(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="anthropic")
        with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
            config.require_api_key()

    def test_require_api_key_error_names_correct_env_var_for_groq(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="groq")
        with pytest.raises(ValueError, match="GROQ_API_KEY"):
            config.require_api_key()


# ── Provider Key Env Var Mapping ──────────────────────────────────────────


class TestProviderKeyMapping:
    """Verify the provider-to-env-var mapping is complete and correct."""

    def test_all_providers_have_key_mapping(self) -> None:
        for provider in LLMProvider:
            assert provider in _PROVIDER_KEY_ENV_VARS

    def test_get_provider_key_env_var_openai(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="openai")
        assert config.get_provider_key_env_var() == "OPENAI_API_KEY"

    def test_get_provider_key_env_var_anthropic(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="anthropic")
        assert config.get_provider_key_env_var() == "ANTHROPIC_API_KEY"

    def test_get_provider_key_env_var_groq(self) -> None:
        config = BellaConfig(_env_file=None, llm_provider="groq")
        assert config.get_provider_key_env_var() == "GROQ_API_KEY"


# ── Container (§33) ──────────────────────────────────────────────────────


class TestContainer:
    """Verify the DI container construction and factory methods."""

    def test_constructor_stores_config(self) -> None:
        config = BellaConfig(_env_file=None)
        container = Container(config=config)
        assert container.config is config

    def test_config_property_returns_bella_config(self) -> None:
        config = BellaConfig(_env_file=None)
        container = Container(config=config)
        assert isinstance(container.config, BellaConfig)

    def test_for_testing_creates_container(self) -> None:
        container = Container.for_testing()
        assert isinstance(container, Container)
        assert isinstance(container.config, BellaConfig)

    def test_for_testing_applies_overrides(self) -> None:
        container = Container.for_testing(
            llm_provider="anthropic",
            eval_threshold=0.90,
            llm_api_key="test-key",
        )
        assert container.config.llm_provider == LLMProvider.ANTHROPIC
        assert container.config.eval_threshold == 0.90
        assert container.config.llm_api_key == "test-key"

    def test_for_testing_uses_defaults_when_no_overrides(self) -> None:
        container = Container.for_testing()
        assert container.config.llm_provider == LLMProvider.OPENAI
        assert container.config.eval_threshold == 0.80

    def test_for_testing_ignores_env_file(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The for_testing factory should not read .env files."""
        container = Container.for_testing()
        # With clean env and no .env, defaults should apply
        assert container.config.llm_provider == LLMProvider.OPENAI

    def test_from_env_creates_container_with_env_resolution(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("BELLA_LLM_PROVIDER", "groq")
        monkeypatch.setenv("GROQ_API_KEY", "gsk-test")
        container = Container.from_env()
        assert container.config.llm_provider == LLMProvider.GROQ
        assert container.config.llm_api_key == "gsk-test"
