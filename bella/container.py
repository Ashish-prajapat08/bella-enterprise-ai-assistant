"""Composition root — constructs and wires all dependencies at startup (§33).

This module provides the single ``Container`` class responsible for building
the complete dependency graph. Every agent, engine, and service receives its
dependencies through this container — never through global singletons, hidden
imports, or module-level state.

The container is constructed once at startup and is shared identically by the
CLI entry point, the FastAPI application, and the test suite. Tests use the
``for_testing`` factory method to inject fakes without monkey-patching.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from bella.llm.base import LLMGateway
from bella.llm.fake import FakeLLMGateway
from bella.governance.decision_engine import DecisionEngine
from bella.governance.guardrails import GuardrailManager
from bella.agents.reflection.agent import ReflectionAgent
from bella.eval.harness import EvaluationHarness

from bella.config import BellaConfig
from bella.memory.database import close_db, init_db, init_db_in_memory
from bella.memory.repositories import (
    AuditLogRepository,
    BudgetCategoryRepository,
    ConversationTurnRepository,
    EvalRunRepository,
    PromptVersionRepository,
    SessionRepository,
    TodoItemRepository,
    VendorMatchCacheRepository,
)
from bella.memory.session_store import SessionStore
from bella.orchestration.workflow import WorkflowEngine
from bella.orchestration.planner import PlannerAgent
from bella.orchestration.intent import IntentClassifier, FakeIntentClassifier
from bella.agents.budget.agent import BudgetAgent
from bella.agents.vendor.agent import VendorAgent
from bella.agents.timeline.agent import TimelineAgent
from bella.agents.knowledge.agent import KnowledgeAgent
from bella.memory.sqlite_repositories import (
    SqliteAuditLogRepository,
    SqliteBudgetCategoryRepository,
    SqliteConversationTurnRepository,
    SqliteEvalRunRepository,
    SqlitePromptVersionRepository,
    SqliteSessionRepository,
    SqliteTodoItemRepository,
    SqliteVendorMatchCacheRepository,
)


class Container:
    """Central dependency-injection container for the BELLA system.

    Constructs the full dependency graph once at startup and provides
    access to every component via typed properties. Components are added
    incrementally as each module is implemented per the build order (§81).

    Design decisions:
    - Manual construction (no DI framework) — adequate for this scope,
      zero external dependency, and explicit enough to audit.
    - Factory methods (``from_env``, ``for_testing``) encode the two
      standard construction paths, so the wiring is identical across
      CLI, API, and tests.
    - Components that require expensive initialization (DB connections,
      vector stores, LLM clients) will be lazy-initialized as properties
      when their modules are implemented.
    """

    def __init__(
        self,
        config: BellaConfig,
        db_conn: Optional[sqlite3.Connection] = None,
    ) -> None:
        self._config = config
        self._db_conn = db_conn

        # ── Repository instances (constructed lazily on first DB access) ──
        self._session_repo: Optional[SessionRepository] = None
        self._turn_repo: Optional[ConversationTurnRepository] = None
        self._budget_repo: Optional[BudgetCategoryRepository] = None
        self._todo_repo: Optional[TodoItemRepository] = None
        self._vendor_cache_repo: Optional[VendorMatchCacheRepository] = None
        self._prompt_repo: Optional[PromptVersionRepository] = None
        self._eval_repo: Optional[EvalRunRepository] = None
        self._audit_repo: Optional[AuditLogRepository] = None
        self._session_store: Optional[SessionStore] = None

        # ── LLM Gateway (Module 3) ──
        self._llm_gateway: Optional[LLMGateway] = None

        # ── Decision Engine (Module 10) ──
        self._decision_engine = DecisionEngine(self._config)

        # ── Guardrails (Module 12) ──
        self._guardrails = GuardrailManager()

        # ── Orchestration & Agents (Module 11) ──
        self._workflow_engine: Optional[WorkflowEngine] = None
        self._reflection_agent = ReflectionAgent()
        self._eval_harness: Optional[EvaluationHarness] = None

        # If a DB connection was provided, wire up repositories immediately
        if db_conn is not None:
            self._wire_repositories(db_conn)

    def _wire_repositories(self, conn: sqlite3.Connection) -> None:
        """Construct all SQLite repository implementations from a connection."""
        self._session_repo = SqliteSessionRepository(conn)
        self._turn_repo = SqliteConversationTurnRepository(conn)
        self._budget_repo = SqliteBudgetCategoryRepository(conn)
        self._todo_repo = SqliteTodoItemRepository(conn)
        self._vendor_cache_repo = SqliteVendorMatchCacheRepository(conn)
        self._prompt_repo = SqlitePromptVersionRepository(conn)
        self._eval_repo = SqliteEvalRunRepository(conn)
        self._audit_repo = SqliteAuditLogRepository(conn)
        self._session_store = SessionStore(
            session_repo=self._session_repo,
            turn_repo=self._turn_repo,
            budget_repo=self._budget_repo,
            todo_repo=self._todo_repo,
            vendor_cache_repo=self._vendor_cache_repo,
            audit_repo=self._audit_repo,
        )



    # ── Properties ───────────────────────────────────────────────────

    @property
    def config(self) -> BellaConfig:
        """The resolved, typed configuration for the system."""
        return self._config

    @property
    def decision_engine(self) -> DecisionEngine:
        """The governance rules engine (Module 10)."""
        return self._decision_engine

    @property
    def guardrails(self) -> GuardrailManager:
        """The safety and boundary enforcement manager (Module 12)."""
        return self._guardrails

    @property
    def reflection_agent(self) -> ReflectionAgent:
        """The Reflection Agent (Module 13)."""
        return self._reflection_agent

    @property
    def eval_harness(self) -> EvaluationHarness:
        """The Evaluation Harness (Module 13)."""
        if self._eval_harness is None:
            self._eval_harness = EvaluationHarness(
                llm_gateway=self.llm_gateway,
                decision_engine=self._decision_engine
            )
        return self._eval_harness

    @property
    def workflow_engine(self) -> WorkflowEngine:
        """The execution orchestration layer (Module 11)."""
        if self._workflow_engine is None:
            assert self._session_store is not None, "Database not initialized. Call init_db() first."
            
            from bella.orchestration.intent import LLMIntentClassifier, FakeIntentClassifier
            from bella.llm.fake import FakeLLMGateway
            
            # §33, §45: Production uses LLMIntentClassifier; for_testing uses FakeIntentClassifier.
            if isinstance(self.llm_gateway, FakeLLMGateway):
                intent_classifier = FakeIntentClassifier()
            else:
                intent_classifier = LLMIntentClassifier(self.llm_gateway)
                
            self._planner = PlannerAgent(intent_classifier=intent_classifier)
            from bella.agents.vendor.dataset import DEMO_VENDORS
            self._agents = [
                BudgetAgent(),
                VendorAgent(vendor_dataset=DEMO_VENDORS),
                TimelineAgent(),
                KnowledgeAgent(llm_gateway=self.llm_gateway),
            ]
            from bella.orchestration.production_invoker import ProductionAgentInvoker
            
            self._workflow_engine = WorkflowEngine(
                session_store=self._session_store,
                decision_engine=self._decision_engine,
                planner=self._planner,
                agents=self._agents,
                agent_invoker=ProductionAgentInvoker().invoke,
            )
        return self._workflow_engine

    @property
    def db_connection(self) -> Optional[sqlite3.Connection]:
        """The underlying database connection, if initialized."""
        return self._db_conn

    @property
    def session_repo(self) -> SessionRepository:
        """Session repository instance."""
        assert self._session_repo is not None, "Database not initialized. Call init_db() first."
        return self._session_repo

    @property
    def turn_repo(self) -> ConversationTurnRepository:
        """Conversation turn repository instance."""
        assert self._turn_repo is not None, "Database not initialized. Call init_db() first."
        return self._turn_repo

    @property
    def budget_repo(self) -> BudgetCategoryRepository:
        """Budget category repository instance."""
        assert self._budget_repo is not None, "Database not initialized. Call init_db() first."
        return self._budget_repo

    @property
    def todo_repo(self) -> TodoItemRepository:
        """Todo item repository instance."""
        assert self._todo_repo is not None, "Database not initialized. Call init_db() first."
        return self._todo_repo

    @property
    def vendor_cache_repo(self) -> VendorMatchCacheRepository:
        """Vendor match cache repository instance."""
        assert self._vendor_cache_repo is not None, "Database not initialized. Call init_db() first."
        return self._vendor_cache_repo

    @property
    def prompt_repo(self) -> PromptVersionRepository:
        """Prompt version repository instance."""
        assert self._prompt_repo is not None, "Database not initialized. Call init_db() first."
        return self._prompt_repo

    @property
    def eval_repo(self) -> EvalRunRepository:
        """Eval run repository instance."""
        assert self._eval_repo is not None, "Database not initialized. Call init_db() first."
        return self._eval_repo

    @property
    def audit_repo(self) -> AuditLogRepository:
        """Audit log repository instance."""
        assert self._audit_repo is not None, "Database not initialized. Call init_db() first."
        return self._audit_repo

    @property
    def session_store(self) -> SessionStore:
        """High-level session lifecycle store."""
        assert self._session_store is not None, "Database not initialized. Call init_db() first."
        return self._session_store

    @property
    def llm_gateway(self) -> LLMGateway:
        """Provider-agnostic LLM Gateway (§20, EG-1)."""
        assert self._llm_gateway is not None, (
            "LLM Gateway not initialized. Call init_llm() or use for_testing()."
        )
        return self._llm_gateway

    @llm_gateway.setter
    def llm_gateway(self, gateway: LLMGateway) -> None:
        """Allow injection of a custom gateway (e.g., FakeLLMGateway in tests)."""
        self._llm_gateway = gateway

    # ── Lifecycle ────────────────────────────────────────────────────

    def init_db(self) -> None:
        """Initialize the database connection and wire repositories.

        Called once at startup after construction. Separated from __init__
        so that the Container can exist without a database (useful for
        config-only tests).
        """
        if self._db_conn is not None:
            return  # Already initialized
        self._db_conn = init_db(self._config.db_url.replace("sqlite:///", ""))
        self._wire_repositories(self._db_conn)

    def init_llm(self) -> None:
        """Initialize the LLM Gateway from config.

        Constructs the provider adapter and composed gateway using
        the factory. Requires a valid API key in config.
        Called separately from init_db() so tests can skip it.
        """
        if self._llm_gateway is not None:
            return  # Already initialized
        from bella.llm.factory import build_gateway

        self._llm_gateway = build_gateway(self._config)

    def close(self) -> None:
        """Release resources (database connection)."""
        if self._db_conn is not None:
            close_db(self._db_conn)
            self._db_conn = None

    # ── Factory Methods ──────────────────────────────────────────────

    @classmethod
    def from_env(cls) -> Container:
        """Create a Container from environment-resolved configuration.

        This is the standard startup path for CLI and FastAPI entry points.
        Configuration is resolved from defaults → ``.env`` → environment
        variables per the layered precedence defined in §31.

        Note: call ``init_db()`` after construction to initialize
        the database and repositories.
        """
        return cls(config=BellaConfig())

    @classmethod
    def for_testing(cls, **config_overrides: Any) -> Container:
        """Create a Container with an in-memory database for test isolation.

        Disables ``.env`` file loading to ensure full test isolation.
        Uses an in-memory SQLite database so tests don't touch disk.
        Any configuration value can be overridden via keyword arguments,
        supporting §31's runtime-override layer.
        """
        config = BellaConfig(_env_file=None, **config_overrides)
        conn = init_db_in_memory()
        container = cls(config=config, db_conn=conn)
        container._llm_gateway = FakeLLMGateway()  # noqa: SLF001 — factory wiring
        return container
