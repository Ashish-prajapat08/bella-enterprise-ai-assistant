"""Shared test fixtures for BELLA test suite.

The ``clean_bella_env`` fixture runs automatically before every test,
removing all BELLA-related environment variables to ensure test isolation.
No test result should depend on the developer's personal ``.env`` or
shell environment.
"""

import pytest

_BELLA_ENV_VARS = [
    # BELLA_-prefixed settings (§32)
    "BELLA_LLM_PROVIDER",
    "BELLA_LLM_MODEL",
    "BELLA_LLM_API_KEY",
    "BELLA_DB_URL",
    "BELLA_VECTOR_STORE_PATH",
    "BELLA_EVAL_THRESHOLD",
    "BELLA_VENDOR_CONFIDENCE_FLOOR",
    "BELLA_LOG_LEVEL",
    "BELLA_ENABLE_REFLECTION",
    "BELLA_SESSION_IDLE_TIMEOUT_MIN",
    "BELLA_ADMIN_API_KEY",
    "BELLA_LLM_MAX_RETRIES",
    "BELLA_LLM_RETRY_BASE_DELAY_SEC",
    "BELLA_MAX_TOKENS_PER_TURN",
    # Provider API keys — not BELLA_-prefixed (§32)
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
]


@pytest.fixture(autouse=True)
def clean_bella_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove all BELLA-related environment variables before each test.

    This ensures complete isolation: a developer with OPENAI_API_KEY set
    in their shell will not get different test results than CI, and a
    local ``.env`` file will not leak into test assertions.
    """
    for var in _BELLA_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
