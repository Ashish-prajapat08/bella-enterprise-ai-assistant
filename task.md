# BELLA — Implementation Task Tracker

## Module 1: Configuration & Container (§31, §32, §33)
- [x] `pyproject.toml` — Project metadata and dependencies
- [x] `.env.example` — Environment variable template
- [x] `.gitignore` — Git ignore rules
- [x] `bella/__init__.py` — Package initialization
- [x] `bella/config.py` — Typed configuration (§31, §32)
- [x] `bella/container.py` — DI composition root (§33)
- [x] `tests/conftest.py` — Test isolation fixtures
- [x] `tests/unit/test_config.py` — Config and container unit tests
- [x] Verify all tests pass (59/59 passed)
- [x] Verify all defaults match §32

## Module 2: Memory Schemas & Session Store (§29, §30, §53, §55)
- [x] `bella/memory/__init__.py` — Package initialization
- [x] `bella/memory/models.py` — All domain models (§15, §29, §30)
- [x] `bella/memory/state.py` — ConversationState with field ownership (§53)
- [x] `bella/memory/repositories.py` — Abstract repository interfaces (§33)
- [x] `bella/memory/database.py` — SQLite schema DDL and connection management (§55)
- [x] `bella/memory/sqlite_repositories.py` — SQLite repository implementations (§55)
- [x] `bella/memory/session_store.py` — Session lifecycle facade (§38, §54)
- [x] `bella/container.py` — Updated with repository and session store wiring
- [x] `tests/unit/test_models.py` — Domain model validation tests (42 tests)
- [x] `tests/unit/test_state.py` — ConversationState tests (15 tests)
- [x] `tests/unit/test_database.py` — Schema and constraint tests (6 tests)
- [x] `tests/unit/test_repositories.py` — SQLite repository tests (31 tests)
- [x] `tests/unit/test_session_store.py` — Session lifecycle tests (20 tests)
- [x] Verify all tests pass (173/173 passed, 0 warnings)
- [x] Verify Module 1 regression (59/59 still passing)
- [x] Fix datetime.utcnow() deprecation → datetime.now(UTC)

## Module 3: LLM Gateway (§20, EG-1)
- [x] `bella/llm/__init__.py` — Package initialization
- [x] `bella/llm/errors.py` — Typed error hierarchy with retriability classification (§34)
- [x] `bella/llm/models.py` — Provider-agnostic request/response value objects (§28, §30)
- [x] `bella/llm/base.py` — LLMGateway + ProviderAdapter abstract interfaces (§33)
- [x] `bella/llm/retry.py` — Configurable exponential backoff with jitter (§34)
- [x] `bella/llm/adapters/__init__.py` — Adapters package
- [x] `bella/llm/adapters/openai_adapter.py` — OpenAI Chat Completions adapter
- [x] `bella/llm/adapters/anthropic_adapter.py` — Anthropic Messages adapter (via httpx)
- [x] `bella/llm/gateway.py` — ComposedLLMGateway with retry + config defaults
- [x] `bella/llm/fake.py` — FakeLLMGateway for zero-network unit tests (§58, EG-4)
- [x] `bella/llm/factory.py` — Gateway factory from BellaConfig (§33)
- [x] `bella/container.py` — Updated with LLM Gateway wiring + FakeLLMGateway in for_testing()
- [x] `tests/unit/test_llm.py` — 64 tests (models, errors, retry, fake, adapters, factory, container)
- [x] Verify all tests pass (237/237 passed, 0 failures)
- [x] Verify Module 1 regression (59/59 still passing)
- [x] Verify Module 2 regression (114/114 still passing)

## Module 4: Tool Interfaces & Tool Registry (§44)
- [x] `bella/agents/__init__.py` — Package initialization
- [x] `bella/agents/base.py` — Tool, Agent, ToolRequest, ToolResult, ToolMetadata, ParameterSchema, StateSlice
- [x] `bella/agents/registry.py` — ToolRegistry (registration, discovery, authorization, execution)
- [x] `bella/agents/fake.py` — FakeTool + FakeAgent for zero-network testing (§58)
- [x] `tests/unit/test_agents.py` — 62 tests (models, interface, fakes, registry, multi-agent scenario)
- [x] Verify all tests pass (299/299 passed, 0 failures)
- [x] Verify Module 1–3 regression (all still passing)

## Module 5: Planner Agent (§45)
- [x] `bella/orchestration/__init__.py` — Package initialization
- [x] `bella/orchestration/models.py` — UserIntent, ConversationStage, IntentClassification, PlanStep, ExecutionPlan, PlannerResult
- [x] `bella/orchestration/intent.py` — IntentClassifier interface + LLMIntentClassifier + FakeIntentClassifier
- [x] `bella/orchestration/planner.py` — PlannerAgent (intent → plan pipeline, clarification, greeting/OOS handling)
- [x] `tests/unit/test_planner.py` — 57 tests (models, classifier, parsing, planning, multi-intent, edge cases)
- [x] Verify all tests pass (57/57 Module 5, 0 failures)
- [x] Verify Module 1–4 regression (all still passing)

## Module 6: Budget Agent (§46)
- [x] `bella/agents/budget/__init__.py` — Package initialization
- [x] `bella/agents/budget/models.py` — BudgetSummary, CategorySummary, AllocationRecommendation, OverallocationResult, BudgetRecommendation
- [x] `bella/agents/budget/engine.py` — Deterministic budget calculation engine (summary, overallocation, recommendations, savings)
- [x] `bella/agents/budget/tools.py` — 5 tools: GetBudgetSummary, UpdateBudgetCategory, CheckOverallocation, RecommendAllocations, FindSavings
- [x] `bella/agents/budget/agent.py` — BudgetAgent implementing Agent interface
- [x] `tests/unit/test_budget_runner.py` — 62 tests (models, engine, tools, agent, registry integration, scenarios)
- [x] Verify all tests pass (62/62 Module 6, 0 failures)
- [x] Verify Module 1–5 not modified (frozen)

## Module 7: Vendor Agent (§47)
- [x] `bella/agents/vendor/__init__.py` — Package initialization
- [x] `bella/agents/vendor/models.py` — ScoringWeights, VendorScoreResult, VendorRecommendation, VendorSearchResult, MissingInformation, ConfidenceLevel
- [x] `bella/agents/vendor/scoring.py` — Deterministic scoring engine (budget_fit, location_fit, style_fit, rating, availability, composite)
- [x] `bella/agents/vendor/engine.py` — Ranking, filtering, recommendation generation, differentiator explanation
- [x] `bella/agents/vendor/tools.py` — 2 tools: SearchVendors, ComputeMatchScore
- [x] `bella/agents/vendor/agent.py` — VendorAgent implementing Agent interface
- [x] `tests/unit/test_vendor_runner.py` — 65 tests (scoring factors, composite, confidence, ranking, tools, agent, registry, scenarios)
- [x] Verify all tests pass (65/65 Module 7, 0 failures)
- [x] Verify Module 1–6 not modified (frozen)

## Module 8: Timeline Agent (§48)
- [x] `bella/agents/timeline/__init__.py` — Package initialization
- [x] `bella/agents/timeline/models.py` — RiskLevel, TimelineRisk, TimelineHealth, MilestoneRecommendation, TimelineRecommendation, DependencyValidationResult
- [x] `bella/agents/timeline/engine.py` — Deterministic dependency engine (DAG validation, critical path, risks, milestones)
- [x] `bella/agents/timeline/tools.py` — 3 tools: GetTimelineHealth, GetTimelineRecommendation, AddMilestone (DAG-aware)
- [x] `bella/agents/timeline/agent.py` — TimelineAgent implementing Agent interface
- [x] `tests/unit/test_timeline_runner.py` — 31 tests (models, DAG, critical path, risks, recommendations, tools, agent, registry)
- [x] Verify all tests pass (31/31 Module 8, 0 failures)
- [x] Verify Module 1–7 not modified (frozen)

## Module 9: Knowledge Agent (§49)
- [x] `bella/agents/knowledge/__init__.py` — Package initialization
- [x] `bella/agents/knowledge/models.py` — Value objects: RetrievedDocument, RetrievalConfidence, RetrievalResult, RelevanceGrade
- [x] `bella/agents/knowledge/engine.py` — RAG pipeline: Query transform, Hybrid Retrieval (dense+BM25), RRF, Reranking, Grading, Graph lookup
- [x] `bella/agents/knowledge/tools.py` — Tools: retrieve_hybrid, rerank_candidates, graph_lookup, grade_context_relevance
- [x] `bella/agents/knowledge/agent.py` — KnowledgeAgent implementing Agent interface
- [x] `tests/unit/test_knowledge_runner.py` — Zero-network tests for all knowledge logic
- [x] Verify all tests pass
- [x] Verify previous modules (1-8) not modified

## Module 10: Decision Engine (§52)
- [x] `bella/governance/__init__.py` — Package initialization
- [x] `bella/governance/models.py` — Value objects for gating results
- [x] `bella/governance/decision_engine.py` — Deterministic gating evaluation engine
- [x] `bella/container.py` — Wire DecisionEngine into DI container
- [x] `tests/unit/test_decision_engine.py` — Zero-network tests for thresholds
- [x] Run complete regression suite
- [x] Verify Module 1-9 not modified (except container wiring)

## Module 11: Workflow Engine (§51)
- [x] `bella/orchestration/workflow.py` — WorkflowEngine implementation
- [x] `bella/container.py` — Wire WorkflowEngine into DI container
- [x] `tests/unit/test_workflow_engine.py` — Zero-network tests for orchestration
- [x] Run complete regression suite
- [x] Verify Module 1-10 not modified (except container wiring)

## Module 12: Guardrails (§43)
- [x] `bella/governance/guardrails.py` — Guardrail checks implementation
- [x] `bella/container.py` — Wire GuardrailManager into DI container
- [x] `tests/unit/test_guardrails.py` — Zero-network tests for guardrails
- [x] Run complete regression suite
- [x] Verify Module 1-11 not modified (except container wiring)

## Module 13: Reflection Agent (§50)
- [x] `bella/eval/harness.py` — Evaluation Harness implementation
- [x] `bella/agents/reflection/agent.py` — Reflection Agent implementation
- [x] `bella/container.py` — Wire into DI container
- [x] `tests/unit/test_eval_harness.py` — Zero-network tests for eval
- [x] `tests/unit/test_reflection_agent.py` — Zero-network tests for reflection
- [x] Run complete regression suite
- [x] Verify Module 1-12 not modified (except container wiring)

## Module 14: FastAPI Layer (§27)
- [ ] `bella/api/models.py` — API Contract Models
- [ ] `bella/api/dependencies.py` — FastAPI DI setup
- [ ] `bella/api/routes.py` — API endpoints implementation
- [ ] `bella/api/main.py` — FastAPI application and lifecycle
- [ ] `tests/unit/test_api.py` — Zero-network TestClient tests
- [ ] Run complete regression suite
- [ ] Verify Module 1-13 not modified (except container wiring)

## Module 15: API Layer CLI (or CLI if separate)
- [x] Implementation of CLI Interface
- [x] Integration with WorkflowEngine and Guardrails
- [x] Verify no duplicated business logic

## Module 16: CLI — main.py
- [x] `bella/main.py` - Application Bootstrap and DI root
- [x] `tests/integration/test_e2e.py` - E2E Integration tests
- [x] Run complete regression and integration suites
- [x] Generate Module 15/16 Engineering Report
- [x] Final architecture validation
