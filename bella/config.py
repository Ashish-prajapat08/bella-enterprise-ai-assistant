"""Application configuration — resolved once at startup, injected everywhere (§31).

This module provides the single typed configuration object that every agent,
engine, and service in the BELLA system receives through dependency injection
(§33). No component reads environment variables directly; all configuration
is resolved here at startup and injected via the Container.
"""

import os
from enum import Enum
from typing import Optional

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(str, Enum):
    """Supported LLM providers (§32, EG-1)."""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GROQ = "groq"


class LogLevel(str, Enum):
    """Supported logging verbosity levels (§35)."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


_PROVIDER_KEY_ENV_VARS: dict[LLMProvider, str] = {
    LLMProvider.OPENAI: "OPENAI_API_KEY",
    LLMProvider.ANTHROPIC: "ANTHROPIC_API_KEY",
    LLMProvider.GROQ: "GROQ_API_KEY",
}
"""Maps each LLM provider to its canonical, non-BELLA-prefixed API key env var (§32)."""


class BellaConfig(BaseSettings):
    """Single typed configuration for the BELLA system.

    Configuration precedence, from lowest to highest (§31):
    1. Hardcoded defaults (defined on each field below)
    2. Values from a ``.env`` file in the working directory
    3. Real environment variables (BELLA_-prefixed except provider API keys)
    4. Explicit keyword arguments to the constructor (runtime override)

    The API keys for LLM providers use their canonical env var names
    (OPENAI_API_KEY, ANTHROPIC_API_KEY, GROQ_API_KEY) without the BELLA_
    prefix, per §32. These are resolved by a model validator after all
    other config sources are applied.
    """

    model_config = SettingsConfigDict(
        env_prefix="BELLA_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── LLM Provider (§32) ───────────────────────────────────────────

    llm_provider: LLMProvider = Field(
        default=LLMProvider.OPENAI,
        description="Active LLM provider: openai | anthropic | groq",
    )
    llm_model: str = Field(
        default="gpt-4.1",
        description="Model identifier for the active provider",
    )
    llm_api_key: str = Field(
        default="",
        description=(
            "API key for the active LLM provider. Auto-resolved from the "
            "provider-specific env var (OPENAI_API_KEY / ANTHROPIC_API_KEY / "
            "GROQ_API_KEY) when not set explicitly."
        ),
    )

    # ── Persistence (§32) ────────────────────────────────────────────

    db_url: str = Field(
        default="sqlite:///./bella.db",
        description="Database connection string",
    )
    vector_store_path: str = Field(
        default="./data/chroma",
        description="Path to the local vector store",
    )

    # ── Governance Thresholds (§32, §52) ─────────────────────────────

    eval_threshold: float = Field(
        default=0.80,
        ge=0.0,
        le=1.0,
        description=(
            "Minimum eval score for the Decision Engine's prompt promotion gate. "
            "A proposed prompt version must strictly exceed this threshold to be "
            "promoted; ties are treated as rejections (§37)."
        ),
    )
    vendor_confidence_floor: float = Field(
        default=0.60,
        ge=0.0,
        le=1.0,
        description=(
            "Minimum vendor match confidence to display results (§47, §52). "
            "Below this threshold, the Vendor Agent abstains rather than "
            "returning low-confidence matches."
        ),
    )

    # ── Logging (§32) ────────────────────────────────────────────────

    log_level: LogLevel = Field(
        default=LogLevel.INFO,
        description="Logging verbosity",
    )

    # ── Feature Flags (§32) ──────────────────────────────────────────

    enable_reflection: bool = Field(
        default=True,
        description="Enable the Reflection Agent post-session processing (§50)",
    )

    # ── Session Management (§32, §54) ────────────────────────────────

    session_idle_timeout_min: int = Field(
        default=30,
        gt=0,
        description="Minutes of inactivity before a session is marked idle",
    )

    # ── Admin (§32) ──────────────────────────────────────────────────

    admin_api_key: Optional[str] = Field(
        default=None,
        description="API key for the admin sub-router (§61)",
    )

    # ── LLM Resilience (§34) ─────────────────────────────────────────

    llm_max_retries: int = Field(
        default=3,
        ge=1,
        description="Maximum retry attempts for LLM provider calls before failover or failure",
    )
    llm_retry_base_delay_sec: float = Field(
        default=1.0,
        gt=0.0,
        description="Base delay in seconds for exponential backoff on LLM retries",
    )

    # ── Token Budget (§60) ───────────────────────────────────────────

    max_tokens_per_turn: int = Field(
        default=4096,
        gt=0,
        description="Per-turn token ceiling for cost and latency control",
    )

    # ── Provider API Keys (Loaded directly from .env) ─────────────────
    
    openai_api_key: Optional[str] = Field(
        default=None,
        validation_alias="OPENAI_API_KEY",
        description="OpenAI API Key",
    )
    anthropic_api_key: Optional[str] = Field(
        default=None,
        validation_alias="ANTHROPIC_API_KEY",
        description="Anthropic API Key",
    )
    groq_api_key: Optional[str] = Field(
        default=None,
        validation_alias="GROQ_API_KEY",
        description="Groq API Key",
    )

    # ── Validators ───────────────────────────────────────────────────

    @model_validator(mode="after")
    def _resolve_provider_api_key(self) -> "BellaConfig":
        """Auto-resolve the active provider's API key from its canonical env var.

        Provider API keys use non-BELLA-prefixed env var names per §32
        (e.g., OPENAI_API_KEY). This validator reads them from the fields loaded
        by pydantic-settings.

        If ``llm_api_key`` was already set — via constructor override or via the
        ``BELLA_LLM_API_KEY`` env var — the explicit value takes precedence,
        supporting the §31 runtime-override layer.
        """
        if self.llm_api_key:
            return self
            
        if self.llm_provider == LLMProvider.OPENAI and self.openai_api_key:
            self.llm_api_key = self.openai_api_key
        elif self.llm_provider == LLMProvider.ANTHROPIC and self.anthropic_api_key:
            self.llm_api_key = self.anthropic_api_key
        elif self.llm_provider == LLMProvider.GROQ and self.groq_api_key:
            self.llm_api_key = self.groq_api_key
            
        return self

    # ── Public API ───────────────────────────────────────────────────

    def require_api_key(self) -> str:
        """Return the active provider's API key, raising if absent.

        This is called by the Container when constructing the LLM Gateway —
        not at config-construction time — so that tests can create configs
        without API keys for unit testing purposes (§58).
        """
        if not self.llm_api_key:
            env_var = _PROVIDER_KEY_ENV_VARS.get(
                self.llm_provider, "UNKNOWN_PROVIDER_KEY"
            )
            raise ValueError(
                f"LLM provider '{self.llm_provider.value}' requires environment "
                f"variable {env_var} to be set. No API key was found."
            )
        return self.llm_api_key

    def get_provider_key_env_var(self) -> str:
        """Return the canonical env var name for the active provider's API key."""
        return _PROVIDER_KEY_ENV_VARS.get(
            self.llm_provider, "UNKNOWN_PROVIDER_KEY"
        )
