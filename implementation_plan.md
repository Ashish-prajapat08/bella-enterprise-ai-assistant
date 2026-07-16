# BELLA — Design Review

> **Status:** Awaiting approval before any implementation begins.
> **Reviewer role:** Senior Staff Software Engineer / AI Systems Engineer — implementation only, no architectural changes.

---

## 1. Understanding of the Product

BELLA is an **enterprise-grade, multi-agent conversational planning system** demonstrated through the wedding-planning domain. It is explicitly *not* a chatbot — it is an architectural proof that a single engineer, under a time box, can produce a system with the governance, observability, modularity, and self-improvement discipline of a production enterprise AI platform.

The product solves **fragmented, low-trust decision-making** across three coupled constraints — vendors, budget, and timeline — for an overwhelmed bride/couple persona. Its differentiating claims are:

- **Consolidation over Q&A** — every response reflects the true, current coupled state of budget + timeline + vendors.
- **Never fabricate** — abstention over hallucination, enforced structurally (BR-2, guardrails, corrective RAG loop).
- **Show the work** — explainable match scores, cited sources, visible budget math.
- **Eval-gated self-improvement** — the Reflection Agent cannot self-promote; improvement is governed, not asserted.

The real product is the **codebase itself** — readable, reconstructable, defensible. Six months from now, an engineer must be able to understand every decision without asking the author.

---

## 2. Understanding of the Engineering Philosophy

Eleven principles (Section 4), each with a concrete *prohibition*:

| # | Principle (shorthand) | What I must never do |
|---|---|---|
| 1 | Business Problems before AI | Build capability not traceable to FR-1–FR-10 |
| 2 | Domain before Prompts | Write prompts before the ontology/rules are frozen |
| 3 | Architecture before Code | Write code before contracts (State, Agent, API) are frozen |
| 4 | Systems before Features | Add a feature with no owning agent, no state slice, no test boundary |
| 5 | Ownership before Done | Mark anything done without Definition of Complete (§82) |
| 6 | Production before Prototype | Write code that would need rewriting (not extending) for production |
| 7 | Modularity before Convenience | No agent imports another agent's internals; shared state only |
| 8 | Observability before Guesswork | Every decision point logged with correlation ID |
| 9 | Evaluation before Assumptions | No "improved" claim without before/after eval score |
| 10 | Maintainability before Cleverness | No multi-purpose functions or prompts |
| 11 | Engineering before Hype | No feature justified only by "because AI" |

**My enforcement commitment:** Every module I implement will be checked against this table before marking it complete. I will treat these as hard constraints, not aspirational guidelines.

---

## 3. Understanding of Every Layer

### Layer 1 — Interface Layer (CLI + FastAPI)
- **Responsibility:** Presentation only. Zero business logic.
- **CLI** is primary (per assessment brief). **FastAPI** is a first-class secondary interface, not an afterthought.
- Both surface the same Orchestration Service — no logic duplication.
- FastAPI is async, contract-first (§28), path-versioned (`/v1/...`), with an auth-gated admin sub-router.
- Built *last* (§81, items 11–12) to enforce thinness.

### Layer 2 — Orchestration Layer (Planner Agent + Workflow Engine)
- **Two components, two responsibilities:**
  - **Planner Agent (§45):** Judgment call — what should happen this turn. Decomposes multi-part requests, dispatches to domain agents, merges outputs.
  - **Workflow Engine (§51):** Mechanical reliability — how the plan executes. Compiles plan into executable graph, invokes agents, retries, checkpoints state, enforces state-slice write discipline.
- Separated because "deciding" and "executing reliably" have different change frequencies and failure modes.
- The Workflow Engine is the *only* component aware of the orchestration framework (LangGraph-style).

### Layer 3 — Domain Agent Layer (Vendor, Budget, Timeline, Knowledge)
- Four single-responsibility agents, each owning exactly one state slice.
- **Budget (§46):** Deterministic ledger math. LLM only phrases results, never computes them (BR-7).
- **Vendor (§47):** Deterministic weighted scoring. LLM explains scores, never generates them.
- **Timeline (§48):** Dependency DAG management, cycle detection, lead-time enforcement.
- **Knowledge (§49):** Hybrid RAG pipeline (5 stages) + vendor relationship graph. Strictest abstention rule.
- Communication is exclusively through shared Conversation State (§53) — no direct agent-to-agent imports.

### Layer 4 — Governance Layer (Decision Engine + Guardrails)
- **Decision Engine (§52):** Centralizes every threshold/gate — vendor confidence floor, budget overallocation warning, eval-score gate for prompt promotion. Configuration-driven, not scattered.
- **Guardrails (§43):** Input (prompt-injection detection, context treated as data) and output (PII redaction, hallucination cross-validation, safety check) filtering. Never skipped. Triggers are always logged.
- Neither is optional or bypassable.

### Layer 5 — Data & Model Layer
- **SQLite** (via repository abstraction) for session/budget/todo/audit persistence.
- **Vector store (Chroma/FAISS) + BM25 index** for hybrid retrieval.
- **NetworkX** in-memory graph for vendor relationship / style edges.
- **LLM Gateway** — provider-agnostic adapter. Every agent calls through this; never directly against a provider SDK.

### Off-Path — Reflection Agent (§50)
- Runs post-session, never in the user-facing request path.
- Reads transcripts, critiques prompts, proposes revisions with `status: proposed` only.
- **Cannot self-promote.** Promotion exclusively via Decision Engine's eval gate.
- Both promotions and discards are logged as `EvalRun` records.

---

## 4. Understanding of Every Agent

| Agent | Responsibility | Tools | State Slice (Write) | Key Constraint |
|---|---|---|---|---|
| **Planner** (§45) | Intent decomposition, multi-agent dispatch, output merging | None directly — dispatches via Workflow Engine | `agents_dispatched`, `merged_reply_draft` | Asks clarifying question if intent is ambiguous; never guesses dispatch |
| **Budget** (§46) | Budget ledger CRUD, summaries | `get_budget_summary`, `update_budget_category`, `check_overallocation` | `BudgetCategory` records | LLM never computes dollar figures (BR-7); code computes, LLM phrases |
| **Vendor** (§47) | Filter/rank vendors, explainable scoring | `search_vendors`, `compute_match_score` | `VendorMatchCache` | Deterministic scoring; abstains below confidence floor (Decision Engine); never fabricates (BR-2) |
| **Timeline** (§48) | Todo/milestone management, dependency ordering, lead-time checks | `create_todo_item`, `update_todo_item`, `check_dependency_cycle`, `check_timeline_health` | `TodoItem` records | Validates DAG acyclicity (BR-4); flags lead-time violations visibly (BR-3) |
| **Knowledge** (§49) | Hybrid RAG + graph traversal, cited/grounded content | `retrieve_hybrid`, `rerank_candidates`, `graph_lookup`, `grade_context_relevance` | `citations` | Strictest abstention — weak context → explicit "I don't have enough info" (§40 step 5) |
| **Reflection** (§50) | Post-session prompt critique & revision proposal | `load_transcript`, `critique_prompt`, `propose_prompt_revision`, `request_eval_gate_check` | `PromptVersion` (status: proposed only) | Cannot set `status: active`; that belongs to Decision Engine |

---

## 5. Potential Implementation Risks

### 5.1 — LangGraph Coupling Risk
> The spec references "LangGraph-style state machine" (§51, §62) but never mandates LangGraph as the framework. The Workflow Engine must isolate all framework-specific code. **Risk:** LangGraph's opinionated state management could leak into agent contracts if not carefully abstracted.
>
> **Mitigation:** Build a thin adapter over LangGraph that exposes only the contract from §51. Agents never import LangGraph directly.

### 5.2 — Conversation State Checkpoint Granularity
> The spec requires checkpointing "after every node" (§51). With LangGraph's built-in checkpointing, this is feasible, but the interaction between LangGraph's state model and the spec's exclusive-write-access discipline (§53) needs careful enforcement at the Workflow Engine boundary.
>
> **Mitigation:** The Workflow Engine should validate state diffs after each node — rejecting writes outside declared slices.

### 5.3 — Hybrid Retrieval at Small Corpus Scale
> With only 10–20 documents, BM25 and dense retrieval will have very small candidate pools. RRF fusion and cross-encoder re-ranking may exhibit degenerate behavior (e.g., identical rankings).
>
> **Mitigation:** This is acknowledged in ADR-6. Implement correctly; accept that scores may be less differentiating at this scale. The technique is chosen for the failure mode it prevents.

### 5.4 — Golden Set Construction
> The eval strategy (§37) depends on a fixed golden conversation set (10–15 multi-turn conversations). Creating conversations that are rigorous enough to meaningfully gate prompt promotion is non-trivial.
>
> **Mitigation:** Treat golden set construction as a Phase 0 deliverable, alongside contract freezing.

### 5.5 — Deterministic Stub LLM for Integration Tests
> Integration tests (§59) require a "deterministic stub LLM" with fixed, scripted responses. This stub must handle multi-turn state and produce responses that are coherent enough for state transitions to proceed correctly.
>
> **Mitigation:** Build the stub as a fixture-based lookup keyed on input patterns, not a single canned response.

### 5.6 — Cross-Encoder Dependency
> Re-ranking (§40 step 3) requires a cross-encoder model. This introduces a model dependency beyond the LLM Gateway.
>
> **Mitigation:** Use `sentence-transformers` cross-encoder (local, no API call). Document as an explicit dependency.

---

## 6. Missing Implementation Details

> [!IMPORTANT]
> The following are details the spec deliberately does not provide (it is implementation-agnostic). These are not gaps — they are decisions I will need to make during implementation. I will surface each for approval before proceeding.

### 6.1 — Specific LangGraph Version & State Machine Design
The spec says "LangGraph-style" but doesn't prescribe the graph topology. I will need to design the specific node graph for multi-agent dispatch (parallel vs. sequential, fan-out/fan-in for US-10's multi-part requests).

### 6.2 — Vector Store Choice: Chroma vs. FAISS
§55 says "Chroma or FAISS." Both are viable. Chroma provides persistence natively; FAISS requires manual serialization. I will propose a specific choice with rationale before implementing the RAG pipeline.

### 6.3 — Cross-Encoder Model Selection
§40 specifies re-ranking via cross-encoder but doesn't name a model. I will propose a specific `sentence-transformers` cross-encoder model.

### 6.4 — BM25 Implementation
§40 requires sparse BM25 retrieval. The spec doesn't name an implementation. Options: `rank-bm25` (pure Python), or a BM25 index built into the vector store. I will propose before implementing.

### 6.5 — Reciprocal Rank Fusion Parameters
RRF (§40) has a constant `k` (typically 60). The spec doesn't specify this. I will use a standard default and make it configurable.

### 6.6 — Prompt File Format
§42 says prompts are versioned files (`{agent}_v{n}.md`). The internal structure of these files (metadata headers, variable interpolation syntax) is unspecified. I will propose a format.

### 6.7 — CLI UX Design
§27 says CLI is primary, but the spec focuses on the FastAPI contract. The CLI's specific interaction model (REPL? single-command? rich/curses?) is unspecified. I will propose before implementing.

### 6.8 — Session Resume Summary Generation
§54 says a returning session produces "one brief, natural summary turn." Whether this is generated by the Planner or is a Workflow Engine responsibility is unspecified. I will propose.

### 6.9 — Container Composition Root Implementation
§33 requires a `Container` composition root. The spec doesn't prescribe a DI framework (e.g., `dependency-injector`, manual construction). I will propose.

### 6.10 — Vendor Data Schema Details
§15 defines `Vendor` attributes at ontology level. The actual `vendors.json` fixture data (how many vendors, what categories, realistic pricing ranges) needs to be constructed. I will propose sample data design.

---

## 7. Ambiguities That Need Clarification

> [!WARNING]
> These are genuine ambiguities where the spec could be read in more than one way. I need guidance before implementing.

### 7.1 — Couple Profile Ownership
§53's state table says `couple_profile` is writable by "Planner (initial capture), Budget/Vendor/Timeline (incremental updates)." This is the *only* field with multiple writers, which appears to contradict the exclusive-write rule stated in the same section ("No field has more than one declared writer"). 

**Question:** Should `couple_profile` be Planner-owned exclusively (with domain agents requesting profile updates through a Planner callback), or is the multi-writer exception for this field intentional?

### 7.2 — Workflow Engine "Compiling a Plan into an Executable Graph"
§51 says the Workflow Engine "compiles the plan into an executable graph." Does this mean:
- (a) A static, pre-defined graph with conditional edges (the Planner's output selects which nodes activate), or
- (b) A dynamically constructed graph per turn (the Planner literally emits a DAG that the Workflow Engine builds and executes)?

Option (a) is simpler and more aligned with LangGraph's standard patterns. Option (b) is more flexible but significantly more complex.

### 7.3 — Guardrail Placement Relative to Governance Layer
§43 describes guardrails as running on "any content entering an agent's context" (input) and "before any reply reaches the user" (output). But §20 places the Governance Layer *below* the Domain Agent Layer in the diagram. 

**Question:** Are guardrails invoked *by* the Workflow Engine (as pre/post hooks around each agent call), or are they a separate pass that content flows through independently? The diagram suggests the latter; the description suggests the former.

### 7.4 — Decision Engine Invocation Pattern
§52 centralizes thresholds, but the invocation pattern is ambiguous:
- Does each agent *call* the Decision Engine to check a threshold (dependency on the engine)?
- Or does the Workflow Engine call the Decision Engine after each agent to validate outputs?

The second is cleaner (agents don't depend on the engine; the engine is an orchestration concern).

### 7.5 — Knowledge Agent's Graph Ownership vs. Data Layer
§49 says the Knowledge Agent "owns the vendor/style relationship graph." §20 places the graph in the Data & Model Layer. **Question:** Does the Knowledge Agent own the *logic* of graph queries while the graph *storage* lives in the Data layer (consistent with the repository pattern), or does the Knowledge Agent directly hold the NetworkX instance?

### 7.6 — Reflection Agent Trigger Mechanism
§50 says the Reflection Agent "runs after a session closes." §27 says it's "triggered as a background task on session close." **Question:** Is this:
- (a) An in-process background task (e.g., `asyncio.create_task` in FastAPI, or a thread in CLI mode)?
- (b) A separate process/worker?
- (c) A manual trigger via the admin API?

Given v1's single-process scope, I assume (a), but want confirmation.

---

## 8. Suggestions That Improve Implementation WITHOUT Changing Architecture

> [!NOTE]
> These are implementation-quality suggestions only. None changes the architecture, folder structure, module boundaries, or engineering philosophy.

### 8.1 — Use Pydantic v2 for All Domain Models and Contracts
The spec requires strong typing (§25) and contract-first design (§28). Pydantic v2 provides runtime validation, JSON serialization, and schema generation — ideal for enforcing the frozen contracts. It also integrates natively with FastAPI.

### 8.2 — Use `structlog` for Structured Logging
§35 requires JSON-structured logging with `trace_id` and `session_id` on every entry. `structlog` provides context-binding (attach `trace_id` once, it appears on every log in that scope) and JSON rendering — significantly cleaner than manual `json.dumps` on every log call.

### 8.3 — Use UUID7 for All IDs
§29's entities need IDs. UUID7 (time-ordered UUIDs) are sortable by creation time, which makes audit log reconstruction and session ordering trivial without a separate index. Better than UUID4 for this use case.

### 8.4 — Implement State-Slice Write Validation as a Decorator
§51 requires the Workflow Engine to enforce that no agent writes outside its declared state slice. Implementing this as a decorator or context manager that wraps each agent call — computing a state diff and rejecting undeclared writes — makes enforcement automatic and testable.

### 8.5 — Use `contextvar` for Trace ID Propagation
§35/§36 require `trace_id` on every log entry. Using Python's `contextvars` to set the trace ID once per turn and have it automatically propagate to all logging within that call stack eliminates the risk of forgetting to pass it manually.

### 8.6 — Implement the LLM Gateway with an Abstract Base Class + Provider Adapters
§20/EG-1 requires model agnosticism. An ABC (`LLMGateway`) with concrete adapters (`OpenAIAdapter`, `AnthropicAdapter`, `GroqAdapter`) selected by config makes the swap a one-line config change and makes each adapter independently testable.

### 8.7 — Use `aiosqlite` for Async SQLite Access
Since FastAPI is async (§27), and we want the CLI and API to share the same persistence layer, using `aiosqlite` (or SQLAlchemy async with aiosqlite) avoids blocking the event loop during DB operations.

### 8.8 — Build a `FakeLLMGateway` as a First-Class Test Fixture
§58/§59 require LLM-mocked tests. Rather than ad-hoc mocking, build a `FakeLLMGateway` that implements the same ABC as the real gateway, returns fixture-driven responses, and records all calls for assertion — a single, reusable test double.

### 8.9 — Use `alembic` for Database Migrations
While v1 uses SQLite, having migrations from the start (even if there's only one "initial" migration) sets the pattern correctly for the Postgres swap (§56) and avoids schema drift.

### 8.10 — Implement Prompt Version Files with YAML Frontmatter
§42 requires prompts as versioned files with rationale and metadata. Using YAML frontmatter (like a blog post) keeps metadata and content co-located in a single file, diff-friendly and human-readable:
```markdown
---
agent: vendor_agent
version: 2
rationale: "Improved abstention phrasing when no confident match exists"
status: proposed
eval_score: null
---
You are the Vendor Agent...
```

---

## Verification Plan

### Automated Tests
- Unit tests per §58 covering all deterministic business logic
- Integration tests per §59 with deterministic stub LLM
- Evaluation harness per §37 with golden conversation set
- All runnable via: `pytest tests/unit`, `pytest tests/integration`, `python tests/eval/run_eval.py`

### Manual Verification
- End-to-end CLI session demonstrating multi-agent coordination (US-10)
- Provider swap verification (change env var, restart, verify function — FR-8)
- Session persistence round-trip (close session, reopen, verify state — FR-7)
- Reflection Agent demo: at least one promoted and one discarded revision (§10 criterion 2)
- Admin API: inspect evals, manually approve/reject prompt promotion (FR-10)

---

> **Next step:** I am awaiting your approval on this Design Review before beginning implementation. I will also need clarification on the ambiguities listed in Section 7 — specifically items 7.1, 7.2, 7.3, 7.4, 7.5, and 7.6.
>
> Upon approval, I will begin with **Module 1: `config.py` + Container composition root** (§81 item 1), implementing one module at a time per your instructions.
