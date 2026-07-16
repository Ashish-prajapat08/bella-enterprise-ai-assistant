# BELLA — Enterprise Engineering Specification

**Document type:** Engineering Design Specification (not a README, not documentation, not a prompt)
**Domain (demonstration surface):** Wedding planning
**Subject (what is actually being evaluated):** Enterprise-grade agentic AI systems engineering
**Version:** 1.0 — pre-Sprint-1 baseline
**Status:** Single source of truth. Any implementation decision not found here requires an ADR (Section 65) before it is made.

> **Relationship to prior research.** This specification refines and formalizes the architecture sketched during company research and assessment analysis. Two things are elevated here that were previously informal: routing becomes a named **Planner Agent** (not an implicit router function), and the self-improvement loop becomes a named **Reflection Agent** (not a background script). Orchestration mechanics and adjudication rules are also split into two distinct components — the **Workflow Engine** and the **Decision Engine** — for reasons explained in Sections 51–52. This is a refinement of prior thinking, not a contradiction of it: the earlier work identified *what* to build; this document specifies *how it is governed*.

> **How to read this document.** It is organized as 90 numbered sections, in the exact order requested, so completeness can be checked at a glance. Every section either states a decision or states why a decision is deferred and under what condition it must be revisited. Nothing in here is an implementation — no Python, no FastAPI routes, no LangGraph code, no prompt text. Contracts are specified as field tables, not class definitions, precisely so this document remains implementation-agnostic and durable even if the underlying framework changes.

---

## Table of Contents

**Part I — Philosophy & Goals:** [1](#1-vision) Vision · [2](#2-mission) Mission · [3](#3-product-philosophy) Product Philosophy · [4](#4-engineering-philosophy) Engineering Philosophy · [5](#5-company-philosophy-mapping) Company Philosophy Mapping · [6](#6-founder-thinking-mapping) Founder Thinking Mapping · [7](#7-hiring-philosophy-mapping) Hiring Philosophy Mapping · [8](#8-business-goals) Business Goals · [9](#9-engineering-goals) Engineering Goals · [10](#10-definition-of-success) Definition of Success · [11](#11-definition-of-done) Definition of Done · [12](#12-functional-requirements) Functional Requirements · [13](#13-non-functional-requirements) Non-Functional Requirements

**Part II — Domain:** 14 Domain Analysis · 15 Wedding Ontology · 16 Business Rules · 17 User Personas · 18 User Journey · 19 User Stories

**Part III — Architecture & Structure:** 20 Complete Architecture · 21 Architecture Diagrams · 22 C4-Style Diagrams · 23 Folder Structure · 24 Project Structure · 25 Coding Standards · 26 Naming Conventions · 27 FastAPI Design · 28 API Contracts · 29 Database Design · 30 Models · 31 Configuration Strategy · 32 Environment Variables · 33 Dependency Injection Strategy · 34 Error Handling Strategy

**Part IV — Strategies, Agents & Engines:** 35 Logging · 36 Observability · 37 Evaluation · 38 Memory · 39 Knowledge · 40 RAG · 41 Prompt Engineering · 42 Prompt Versioning · 43 Guardrails · 44 Agent Architecture · 45 Planner Agent · 46 Budget Agent · 47 Vendor Agent · 48 Timeline Agent · 49 Knowledge Agent · 50 Reflection Agent · 51 Workflow Engine · 52 Decision Engine · 53 Conversation State · 54 Session Management · 55 Persistence Strategy · 56 Future Scalability

**Part V — Quality, Tradeoffs & Roadmap:** 57 Testing Strategy · 58 Unit Testing · 59 Integration Testing · 60 Performance Strategy · 61 Security Strategy · 62 Tradeoffs · 63 Future Improvements · 64 Roadmap · 65 Architecture Decision Records · 66 README Outline · 67 ARCHITECTURE.md Outline · 68 TRADEOFFS.md Outline

**Part VI — Interview, Execution & Discipline:** 69 Interview Talking Points · 70 Likely CTO Questions · 71 Ideal Answers · 72 Why Every Engineering Decision Exists · 73 Why Every Agent Exists · 74 Why Every Layer Exists · 75 Why This Aligns With DotKonnekt · 76 Why This Aligns With Hiring Philosophy · 77 Why This Demonstrates Ownership · 78 Why This Demonstrates Product Thinking · 79 Why This Demonstrates Engineering Maturity · 80 Implementation Plan · 81 Module-by-Module Build Order · 82 Definition of Complete · 83 Acceptance Criteria · 84 Code Review Checklist · 85 Production Readiness Checklist · 86 Git Commit Strategy · 87 Development Workflow · 88 AI Coding Agent Instructions · 89 Anti-Patterns · 90 Final Engineering Principles

---

# PART I — PHILOSOPHY & GOALS

## 1. Vision

BELLA exists to prove a single claim under real scrutiny: **that a small system, built by one engineer under a time box, can carry the engineering discipline of a production enterprise AI platform.** The domain — wedding planning — is deliberately not the point. It was chosen because it is emotionally high-stakes (a wrong recommendation has real cost to a real person's day), operationally tangled (vendors, budget, and timeline all constrain each other simultaneously), and because it maps onto a real, publicly documented production system, so every architectural choice here can be checked against a live precedent rather than invented in a vacuum.

BELLA is not being built to "answer wedding questions." It is being built so that six months from now, an engineer reading its code can reconstruct every decision that produced it without asking the author a single question. That is the actual product.

## 2. Mission

Ship a modular, observable, model-agnostic, self-improving conversational planning system in which: every agent is independently replaceable; every decision (a vendor match, a budget warning, a prompt rewrite) is traceable to the evidence that produced it; and every claim of "improvement" is backed by a measured evaluation score, never by assertion. The mission is scoped to a single bride/couple persona in a single session-continuity model — deliberately excluding the dual-sided vendor marketplace, payments, and multi-tenant concerns that a real production system would eventually need (see Section 63, Future Improvements).

## 3. Product Philosophy

The product problem is not "brides lack information." It is that brides face **fragmented, low-trust decision-making** across three coupled constraints — who to hire, what it costs, and when it must happen — with no single actor accountable for keeping all three consistent. BELLA's product philosophy follows directly:

- **Consolidate, don't just answer.** Every response that touches budget or timeline must reflect the *current, true* state of both, not a stateless answer to the immediate question.
- **Never fabricate certainty.** A vendor recommendation without sufficient matching evidence is not made — the system says so and offers to narrow the search, rather than guessing.
- **Always show the work.** Match scores, budget math, and retrieved sources are visible and explainable, not hidden behind a confident tone. Confidence must be earned by evidence, not performed by phrasing.
- **Treat the user as time-poor, not knowledge-poor.** The default assumption is that the user *could* find this information themselves, but shouldn't have to reconcile it across six browser tabs. BELLA's value is orchestration and trust, not raw information provision.

## 4. Engineering Philosophy

Eleven principles govern every decision in this document. Each is stated with what it concretely *forbids*, not just what it encourages — a philosophy that cannot reject anything is not a philosophy, it is a poster.

| Principle | What it concretely forbids |
|---|---|
| Business Problems before AI Problems | Building any agent capability that does not trace to a Functional Requirement (Section 12) tied to a real user pain (Section 14) |
| Domain Understanding before Prompts | Writing a single prompt before the Wedding Ontology (15) and Business Rules (16) are frozen |
| Architecture before Code | Writing any implementation before the Conversation State schema (53) and Agent contracts (44) are frozen |
| Systems before Features | Adding a feature that has no owning agent, no state slice, and no test boundary |
| Ownership before Task Completion | Marking a module "done" without an entry in the Definition of Complete (82) and a passing Acceptance Criterion (83) |
| Production before Prototype | Any code path that would need to be rewritten, not extended, to go to production (flagged instead in Tradeoffs, Section 62) |
| Modularity before Convenience | Any agent directly importing another agent's internals rather than communicating through shared state |
| Observability before Guesswork | Any tool call, agent handoff, or guardrail trigger that is not logged with a correlation ID |
| Evaluation before Assumptions | Any claim that the Reflection Agent "improved" the system without a before/after score from the golden set (37) |
| Maintainability before Cleverness | Any single function or prompt doing more than one job because it was "faster to write that way" |
| Engineering before Hype | Any feature whose only justification is "because it's agentic" or "because it's AI," with no Functional Requirement backing it |

## 5. Company Philosophy Mapping

| Company Principle | BELLA Artifact That Embodies It |
|---|---|
| Business Problems before AI Problems | Section 12 (Functional Requirements) — every feature traces to a requirement ID |
| Domain Understanding before Prompts | Section 15 (Wedding Ontology) exists and is frozen before Section 41 (Prompt Engineering) |
| Architecture before Code | Section 53 (Conversation State) and Section 44 (Agent Architecture) precede any implementation phase (Section 80) |
| Systems before Features | Six named agents (45–50) plus two governing engines (51–52), not a growing pile of "capabilities" bolted onto one agent |
| Ownership before Task Completion | Section 82 (Definition of Complete) and Section 83 (Acceptance Criteria) gate every module |
| Production before Prototype | Section 62 (Tradeoffs) documents every prototype-grade shortcut and its production replacement explicitly |
| Modularity before Convenience | Section 33 (Dependency Injection Strategy) — every dependency is injected, nothing is a hidden global |
| Observability before Guesswork | Section 36 (Observability Strategy) — every decision point is traced |
| Evaluation before Assumptions | Section 37 (Evaluation Strategy) gates Section 50 (Reflection Agent) promotions |
| Maintainability before Cleverness | Section 25 (Coding Standards) — single-responsibility rule enforced at function and module level |
| Engineering before Hype | Section 89 (Anti-Patterns) explicitly bans AI-for-AI's-sake additions |

## 6. Founder Thinking Mapping

| Founder-Valued Trait | Concrete BELLA Decision |
|---|---|
| Builders over Prompt Engineers | Deterministic business logic (budget math, timeline sequencing) is written in code, never delegated to an LLM (Sections 46, 48) |
| Owners over Order Takers | The Tradeoffs (62) and ADR (65) sections exist so every non-obvious choice is defended in writing, unprompted |
| Systems Thinkers over Feature Builders | The Planner/Workflow Engine/Decision Engine split (44, 51, 52) exists precisely so "who decides what" is never ambiguous |
| Execution over Ideas | The Implementation Plan (80) is phased and sequenced, not a feature wishlist |
| Curiosity over Comfort | The Knowledge Agent (49) is built with hybrid retrieval + reranking + a corrective loop, not the simplest possible top-k lookup |
| Engineering Discipline over AI Tricks | The Reflection Agent (50) cannot promote its own rewrites without passing the Decision Engine's eval gate |
| Product Thinking over Tutorials | The Wedding Ontology (15) and Business Rules (16) encode real wedding-industry timing norms, not generic to-do-list logic |
| Long-term Maintainability over Short-term Hacks | Section 56 (Future Scalability) is specified *before* a single line of code exists, not retrofitted later |
| Global Thinking over Local Thinking | Section 31 (Configuration Strategy) makes provider, locale, and threshold choices swappable by config, not hardcoded to one market or one model vendor |

## 7. Hiring Philosophy Mapping

| Hiring Value | How This Spec Produces Evidence of It |
|---|---|
| "We hire owners" | This document itself — nobody asked for a 90-section specification; it was produced because ambiguity left for an implementer to guess is a liability, not a convenience |
| "We hire builders" | Every strategy section (35–56) ends in a testable, buildable decision, not a philosophical statement |
| "We hire engineers who think independently" | Section 62 (Tradeoffs) makes visible reasoning, including the option not chosen and why |
| "We hire people who enjoy ambiguity" | Section 14 (Domain Analysis) treats the wedding domain's genuine ambiguity (fuzzy "style" matching, subjective fit) as a first-class design problem, not something to hand-wave |
| "We hire engineers who can justify tradeoffs" | Section 62 and the ADRs (65) exist as dedicated, structured artifacts — not scattered code comments |
| "We hire people who think in systems" | Six agents plus two engines, each single-responsibility, communicating only through shared state (Section 53) |
| "We hire people who solve business problems" | Section 12 (Functional Requirements) ties every capability to Section 14 (Domain Analysis) |
| "We hire engineers who build production software" | Sections 34 (Error Handling), 36 (Observability), 43 (Guardrails), 61 (Security), and 85 (Production Readiness Checklist) exist even though this is "just" an assessment |

## 8. Business Goals

- **BG-1:** Demonstrate a production-viable architecture pattern, not a demo-viable one.
- **BG-2:** Prove domain-specific reasoning (real wedding-planning timing/budget norms), not generic chatbot behavior.
- **BG-3:** Prove governance instincts (guardrails, audit trail, eval-gating) exist by default, not because an assessment brief asked for them.
- **BG-4:** Produce a defensible, explainable recommendation engine — every vendor match or budget warning must be justifiable in one sentence, to a non-technical person, without hand-waving.
- **BG-5:** Make the system's evolution (via the Reflection Agent) itself a governed, observable business process — not a black-box "self-improvement" claim.

## 9. Engineering Goals

- **EG-1: Full model-agnosticism.** Swapping the LLM provider (OpenAI ↔ Anthropic ↔ Groq/Llama) must require a configuration change only — zero code changes in any agent.
- **EG-2: Complete observability.** Any single session must be fully reconstructable after the fact from logs alone — which agent acted, which tools were called, what was retrieved, what was decided, and why.
- **EG-3: Safe self-improvement.** The Reflection Agent's proposed prompt changes are reversible by construction (Section 42) and can never reach a "live" state without clearing the Decision Engine's eval gate (Section 52).
- **EG-4: Independent testability.** Every agent, and both engines, must be unit-testable with the LLM entirely mocked out — no test in the suite should require a live API call to pass.
- **EG-5: Deterministic-first business logic.** Anything with a single correct answer (budget arithmetic, timeline sequencing, dependency ordering) is computed in code. The LLM is used only where genuine judgment or natural language is required — never for arithmetic, never for enforcing a hard business rule.

## 10. Definition of Success

BELLA is successful if and only if all of the following are simultaneously true:

1. The golden evaluation set (Section 37) scores at or above the defined threshold on task completion, budget-math correctness, and citation/groundedness.
2. The Reflection Agent demonstrates at least two full self-improvement cycles in which a proposed prompt version is evaluated, and either promoted (because it scored higher) or discarded (because it did not) — with both outcomes represented at least once in the demo, proving the gate is real and not decorative.
3. Zero instances of a fabricated vendor claim (price, availability, or existence) appear anywhere in the golden set's transcripts.
4. Any session can be fully audited after the fact — every tool call, agent handoff, and prompt version active at the time is reconstructable from logs alone.
5. The LLM provider can be swapped via a single environment variable, with no other code change, and the system continues to function identically.

## 11. Definition of Done

A feature, agent, or module is **Done** only when all of the following hold — this checklist is referenced, not repeated, by every module-level task in Section 81:

- [ ] Implemented against a frozen contract (state schema, API contract, or tool schema — not "roughly matching" one)
- [ ] Unit tested with the LLM mocked (Section 58)
- [ ] Exercised in at least one integration test against the golden conversation set (Section 59)
- [ ] Emits structured logs at every decision point it owns (Section 35)
- [ ] Documented in ARCHITECTURE.md under its owning layer (Section 67)
- [ ] Reviewed against the Code Review Checklist (Section 84) with no unresolved items
- [ ] Has no TODO, hardcoded credential, or print-statement debugging left in the final diff

## 12. Functional Requirements

| ID | Requirement |
|---|---|
| FR-1 | The system shall recommend vendors across six categories (photography, florist, venue, catering, cake, dress) filtered by stated budget, style preference, and location |
| FR-2 | The system shall maintain a budget ledger with category-level allocations and running totals, and shall summarize remaining budget on request |
| FR-3 | The system shall maintain a to-do/milestone list with dependency-aware sequencing tied to a wedding date |
| FR-4 | The system shall recommend articles/checklists relevant to the user's current planning stage, with citations to source material, and shall abstain rather than fabricate when no sufficiently relevant source exists |
| FR-5 | The system shall, after a session concludes, critique its own active prompts against the transcript and propose a versioned revision with a written rationale |
| FR-6 | The system shall evaluate any proposed prompt revision against a fixed golden set before it may replace the active version, and shall roll back automatically if the revision underperforms |
| FR-7 | The system shall persist budget, to-do, and profile state across sessions so a returning user resumes where they left off |
| FR-8 | The system shall support swapping the underlying LLM provider via configuration with no changes to agent logic |
| FR-9 | The system shall expose its capabilities through both a CLI (primary, per the assessment brief) and a documented HTTP API (secondary, Section 27) |
| FR-10 | The system shall provide an administrative surface to inspect evaluation history and to manually approve or reject a pending prompt promotion |

## 13. Non-Functional Requirements

| ID | Requirement | Target |
|---|---|---|
| NFR-1 | Single-agent turn latency | Under 3 seconds, excluding cold-start model loading |
| NFR-2 | Multi-agent (Planner-coordinated) turn latency | Under 6 seconds |
| NFR-3 | Observability coverage | 100% of tool calls and agent handoffs logged with a correlation ID |
| NFR-4 | Portability | Zero agent-level code changes required to swap LLM provider |
| NFR-5 | Testability | 100% of non-LLM business logic (budget, timeline, scoring) unit-testable without any network call |
| NFR-6 | Security | No PII persisted in plaintext logs; no secret ever committed to source or written to a log |
| NFR-7 | Maintainability | No function exceeds a single, statable responsibility; no agent prompt exceeds its own declared scope |
| NFR-8 | Auditability | Any past session's full decision trail reconstructable from persisted logs alone, with no dependency on LLM provider history |
| NFR-9 | Resilience | A single failed tool call or provider timeout degrades gracefully (retry, fallback message) and never crashes the session |

---

*(Continued in Part II — Domain Analysis begins at Section 14.)*

# PART II — DOMAIN

## 14. Domain Analysis

Wedding planning is not chosen as a "cute" demonstration domain — it is chosen because it exhibits four properties that make it a legitimate stand-in for enterprise operational complexity:

1. **Multi-constraint coupling.** A vendor decision is never independent — it changes the budget, which changes what other vendors are affordable, which changes the timeline (a cheaper caterer might have a different lead time). Any system that treats these as three independent Q&A features rather than one coupled state is solving the wrong problem.
2. **Time-boxed sequential dependency.** Tasks have a real-world canonical order (venues are typically booked 9–12 months out; invitations 4–6 months out; final headcounts 2–3 weeks out) and violating that order has real cost. This is a scheduling/dependency-resolution problem wearing a conversational UI.
3. **Information asymmetry.** The user typically does not know what "normal" pricing, availability, or timing looks like. The system must supply calibrated context (typical ranges, typical lead times), not just answer the literal question asked.
4. **High emotional stakes, low tolerance for false confidence.** Unlike a generic Q&A bot, a wrong or invented vendor recommendation has real downstream cost (a couple could contact a florist who doesn't actually serve their date or region). This forces the "never fabricate, always show confidence" product principle (Section 3) to be a hard engineering constraint, not a nicety.

**Explicit non-goals for v1** (documented here, not discovered by accident later): no real-time vendor availability integration (vendor data is a static/mock dataset for this build); no payment or booking transaction flow; no dual-sided vendor-facing experience (Section 17 documents this exclusion explicitly).

## 15. Wedding Ontology

The domain is modeled as the following entities and relationships. This ontology is frozen before any prompt or agent logic is written (Engineering Philosophy, Section 4).

**Entities:**

| Entity | Key Attributes |
|---|---|
| `Couple` | names, wedding_date, total_budget, style_profile, location |
| `StyleProfile` | aesthetic_tags (e.g., boho, classic, modern, rustic), color_palette |
| `BudgetCategory` | category_name, allocated_amount, spent_amount, vendor_ref (nullable) |
| `Vendor` | category, name, price_range, style_tags, location, rating, availability_window |
| `TodoItem` | title, category, due_date, status, depends_on (list of TodoItem ids) |
| `KnowledgeDocument` | title, body, tags, source, publish_context (e.g., "12-months-out", "budgeting") |
| `PromptVersion` | agent_owner, version_number, content_ref, rationale, eval_score, status |
| `ConversationTurn` | speaker, content, timestamp, agent_dispatched, tools_invoked |

**Relationships:**

| Relationship | Cardinality | Meaning |
|---|---|---|
| `Couple` — has — `BudgetCategory` | 1-to-many | A couple's total budget is decomposed into categories |
| `BudgetCategory` — allocatesTo — `Vendor` | 1-to-1 (once decided) | A category may be linked to a chosen vendor |
| `Vendor` — worksWith — `Vendor` | many-to-many | Prior collaboration history between vendors (e.g., a florist and a venue that have worked the same event) — this is the relationship-graph layer that stands in for a production Neo4j "AI Brain" |
| `Vendor` — servesStyle — `StyleProfile` | many-to-many | A vendor's aesthetic fit |
| `TodoItem` — dependsOn — `TodoItem` | many-to-many (DAG, no cycles permitted) | Sequencing constraint |
| `KnowledgeDocument` — relevantTo — `TodoItem` | many-to-many | Drives the Knowledge Agent's contextual recommendations |

A wrong-but-common design mistake is to model `Vendor.worksWith.Vendor` as a flat tag ("compatible vendors: [...]"). It is modeled here as a graph specifically because relationship *strength* and *path* (this florist has worked with that caterer, who has worked with that venue) is exactly the kind of multi-hop reasoning a vector store cannot do and a graph can — this is the deliberate, ontology-level reason the Knowledge Agent (Section 49) owns a graph structure, not just an embeddings index.

## 16. Business Rules

| ID | Rule |
|---|---|
| BR-1 | The sum of all `BudgetCategory.allocated_amount` must not exceed `Couple.total_budget` without an explicit, visible override warning — never a silent overallocation |
| BR-2 | A vendor recommendation must never be shown with a fabricated price or availability claim; if the data does not support a confident match, the system abstains and offers to broaden the search |
| BR-3 | `TodoItem` due dates must respect canonical wedding-industry lead-time windows (e.g., venue booking defaults to 9–12 months pre-wedding, invitations to 4–6 months, final headcount to 2–3 weeks) unless the user explicitly overrides, in which case the override is logged, not silently accepted |
| BR-4 | `TodoItem.dependsOn` may never form a cycle; the Timeline Agent (Section 48) validates this on every write |
| BR-5 | Every vendor match score shown to the user must be decomposable into its contributing factors (budget fit, style fit, location fit) — a bare numeric score with no explanation is not permitted |
| BR-6 | A `PromptVersion` may only transition to `status: active` after passing the eval gate (Section 37); no code path may set this status directly |
| BR-7 | All arithmetic involving money (budget totals, remaining balance) is computed by deterministic code, never by an LLM — an LLM may *phrase* a budget summary but may never be the source of the numbers within it |

## 17. User Personas

**Primary — "The Overwhelmed Planner."** Getting married in 6–14 months, juggling a full-time job alongside planning, wants a single trustworthy place to track decisions rather than six browser tabs and a spreadsheet. Values speed and confidence over exhaustive control.

**Secondary — "The Budget-Conscious Couple."** Has a hard budget ceiling and is more sensitive to overallocation warnings than to style nuance; will disengage if the system ever appears to recommend something outside their stated ceiling without flagging it clearly.

**Explicitly out of scope — "The Wedding Vendor."** In the real production system this specification is informed by, vendors are a first-class dual-sided persona (they receive leads, manage availability, and pay for placement). BELLA v1 deliberately excludes this persona. This is a scope *decision*, documented here so it reads as a boundary, not an oversight — see Section 63 (Future Improvements) for how this would be added.

## 18. User Journey

1. **Session start.** User opens a new or returning session. If returning, persisted budget/todo/profile state (Section 55) is loaded and briefly summarized back to the user.
2. **Context establishment.** Through natural conversation (not a rigid onboarding form), the Planner Agent (Section 45) accumulates `Couple` and `StyleProfile` attributes as they are mentioned, rather than demanding them up front.
3. **Multi-turn planning.** The user moves fluidly between vendor questions, budget questions, timeline questions, and requests for guidance — the Planner routes each turn to one or more of the four domain agents (Vendor, Budget, Timeline, Knowledge) and merges their outputs into one coherent reply.
4. **Session close.** The user ends the session explicitly or via idle timeout (Section 54).
5. **Reflection.** The Reflection Agent (Section 50) runs against the closed session's transcript, proposes prompt revisions if warranted, and logs the outcome — invisible to the user, but fully auditable afterward.
6. **Return visit.** State is resumed; the user is not asked to repeat anything already known.

## 19. User Stories

| ID | Story |
|---|---|
| US-1 | As a bride, I want to ask for vendor recommendations within my stated budget, so that I don't have to research each category separately. |
| US-2 | As a bride, I want to see how a new vendor decision affects my remaining budget immediately, so that I can make realistic tradeoffs. |
| US-3 | As a bride, I want my to-do list to warn me if I'm behind on a typical timeline, so that I don't discover a problem too late to fix it. |
| US-4 | As a bride, I want article/checklist recommendations relevant to *my current stage* of planning, not a generic list, so that I'm not overwhelmed with irrelevant content. |
| US-5 | As a bride, I want the system to tell me honestly when it doesn't have a confident vendor match, so that I trust the matches it *does* give me. |
| US-6 | As a returning user, I want the system to remember my budget and to-do state from my last session, so that I don't have to re-enter it. |
| US-7 | As the engineer operating this system, I want every prompt change to be evaluated before it goes live, so that "self-improvement" cannot silently make the system worse. |
| US-8 | As the engineer operating this system, I want to reconstruct exactly what happened in any past session, so that I can debug a bad outcome without guessing. |
| US-9 | As the engineer operating this system, I want to swap the LLM provider without touching agent code, so that a pricing or capability change upstream doesn't force a rewrite. |
| US-10 | As a bride, I want to ask a multi-part question ("find me a florist and a photographer under budget") and get a coherent single answer, not two disconnected ones. |

---

*(Continued in Part III — Architecture & Structure begins at Section 20.)*

# PART III — ARCHITECTURE & STRUCTURE

## 20. Complete Architecture

BELLA is organized into five layers, each with exactly one reason to change:

1. **Interface Layer** — CLI (primary) and FastAPI (secondary, Section 27). Owns presentation only; contains no business logic.
2. **Orchestration Layer** — the **Planner Agent** (45) and the **Workflow Engine** (51). The Planner decides *what should happen this turn*; the Workflow Engine decides *how that plan is actually executed, retried, and checkpointed*. These are deliberately two different components because "deciding" and "executing reliably" are two different responsibilities that should be able to change independently — swapping the underlying execution framework should never require touching planning logic, and changing planning logic should never require touching retry/checkpoint mechanics.
3. **Domain Agent Layer** — four single-responsibility agents: **Vendor** (47), **Budget** (46), **Timeline** (48), **Knowledge** (49). Each owns exactly one slice of the Conversation State (53) and exposes exactly one contract to the Planner.
4. **Governance Layer** — the **Decision Engine** (52), which centralizes every threshold/rule that gates an outcome (a vendor confidence floor, a budget-overflow warning line, an eval-score gate), and the **Guardrail** subsystem (43), which filters every input and output. Neither of these is optional or bypassable by any agent.
5. **Data & Model Layer** — persistence (55), the vector/graph knowledge store (39–40), and the model-agnostic **LLM Gateway**, which every agent calls through — never directly against a provider SDK.

A sixth component, the **Reflection Agent** (50), sits outside the per-turn request path entirely — it runs post-session, reads transcripts and logs, and can only affect the system's future behavior through the same eval-gated promotion path that any other prompt change would need to clear (Decision Engine, 52). This is a deliberate isolation: the component responsible for *changing* the system's behavior is not allowed to be in the critical path of *serving* a user's request.

## 21. Architecture Diagrams

```
                              ┌───────────────────────────┐
                              │      INTERFACE LAYER        │
                              │   CLI (primary) · FastAPI    │
                              │        (secondary)            │
                              └──────────────┬────────────────┘
                                             │
                              ┌──────────────▼────────────────┐
                              │      ORCHESTRATION LAYER         │
                              │  ┌─────────────┐  ┌────────────┐ │
                              │  │   Planner    │→│  Workflow   │ │
                              │  │   Agent      │  │   Engine    │ │
                              │  └─────────────┘  └──────┬──────┘ │
                              └────────────────────────────┼───────┘
                                                            │
        ┌──────────────────┬──────────────────┬────────────┴─────┬────────────────────┐
        │                   │                   │                    │
┌───────▼──────┐   ┌────────▼───────┐  ┌────────▼───────┐   ┌────────▼────────┐
│ Vendor Agent  │   │ Budget Agent    │  │ Timeline Agent  │   │ Knowledge Agent  │
│ (47)          │   │ (46)            │  │ (48)            │   │ (49) — hybrid    │
│ deterministic │   │ deterministic    │  │ deterministic    │   │ RAG + graph      │
│ scoring        │   │ ledger math       │  │ dependency        │   │ + rerank + cite   │
└───────┬───────┘   └────────┬────────┘  └────────┬────────┘   └────────┬─────────┘
        │                     │                     │                     │
        └──────────────┬──────┴──────────┬──────────┴──────────┬──────────┘
                        │                 │                     │
              ┌─────────▼─────────────────▼─────────────────────▼──────────┐
              │                    GOVERNANCE LAYER                          │
              │   Decision Engine (52) — thresholds & gates                  │
              │   Guardrails (43) — input/output filtering                    │
              └─────────────────────────────┬────────────────────────────────┘
                                             │
              ┌──────────────────────────────▼───────────────────────────────┐
              │                  DATA & MODEL LAYER                            │
              │  SQLite (session/budget/todo) · Vector store + BM25 (articles)  │
              │  NetworkX relationship graph (vendor⇄vendor, vendor⇄style)       │
              │  LLM Gateway (provider-agnostic: OpenAI / Anthropic / Groq)       │
              └──────────────────────────────┬───────────────────────────────┘
                                             │
                              ┌──────────────▼────────────────┐
                              │       REFLECTION AGENT (50)      │
                              │  runs POST-session, outside the   │
                              │  request path; proposes prompt     │
                              │  revisions; cannot self-promote —   │
                              │  must clear the Decision Engine's    │
                              │  eval gate (52) like any other change │
                              └───────────────────────────────────────┘
```

## 22. C4-Style Diagrams

**Level 1 — System Context.**

```
   [Bride / Couple]  <--- conversation --->  [ BELLA SYSTEM ]  <--- API calls --->  [ LLM Provider(s) ]
                                                     |
                                                     └--- reads ---> [ Static Vendor & Knowledge Dataset ]
```

**Level 2 — Containers.**

```
┌────────────────────────────────────────────────────────────────┐
│                          BELLA SYSTEM                             │
│                                                                    │
│   [CLI Container]        [FastAPI Container]                       │
│         │                        │                                 │
│         └────────────┬───────────┘                                  │
│                       ▼                                              │
│           [Orchestration Service Container]                           │
│           (Planner + Workflow Engine + 4 Agents + Decision Engine)     │
│                       │                                                 │
│         ┌─────────────┼─────────────┬───────────────────┐               │
│         ▼             ▼             ▼                   ▼               │
│  [SQLite Store] [Vector+BM25 Store] [Graph Store]  [LLM Gateway]          │
│                                                            │              │
│                                                            ▼              │
│                                                  [External LLM Provider]   │
└────────────────────────────────────────────────────────────────┘
```

**Level 3 — Components (inside the Orchestration Service Container).**

```
Planner Agent → dispatches to → {Vendor Agent, Budget Agent, Timeline Agent, Knowledge Agent}
       │                                              │
       ▼                                              ▼
Workflow Engine (executes, retries, checkpoints)   Decision Engine (thresholds, gates)
       │                                              │
       └──────────────────┬───────────────────────────┘
                           ▼
                    Guardrail Filter (input + output)
                           │
                           ▼
                  Observability Tracer (Section 36)
```

Level 4 (code-level class diagrams) is intentionally not produced in this document — per the governing instruction, this specification stops at component boundaries and contracts (Section 28–30), not implementation.

## 23. Folder Structure

```
bella-ai/
├── README.md
├── ARCHITECTURE.md
├── TRADEOFFS.md
├── docs/
│   └── adr/                        # Architecture Decision Records (Section 65)
├── pyproject.toml
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── bella/
│   ├── main.py                     # CLI entrypoint
│   ├── api/                        # FastAPI interface layer (Section 27)
│   │   ├── app.py
│   │   ├── routes/
│   │   └── schemas/                # request/response contracts (Section 28)
│   ├── orchestration/
│   │   ├── planner.py              # Planner Agent (45)
│   │   └── workflow_engine.py      # Workflow Engine (51)
│   ├── agents/
│   │   ├── base.py                 # shared Agent contract
│   │   ├── vendor_agent.py         # (47)
│   │   ├── budget_agent.py         # (46)
│   │   ├── timeline_agent.py       # (48)
│   │   ├── knowledge_agent.py      # (49)
│   │   └── reflection_agent.py     # (50)
│   ├── governance/
│   │   ├── decision_engine.py      # (52)
│   │   └── guardrails/             # input/output filters (43)
│   ├── rag/
│   │   ├── ingest.py
│   │   ├── hybrid_retriever.py
│   │   ├── reranker.py
│   │   ├── query_transform.py
│   │   ├── corrective.py
│   │   └── graph_index.py          # NetworkX relationship graph
│   ├── memory/
│   │   ├── session_store.py
│   │   └── schemas.py
│   ├── prompts/
│   │   ├── versions/               # frozen prompt version history
│   │   └── prompt_registry.py      # (42)
│   ├── llm/
│   │   └── gateway.py              # provider-agnostic adapter
│   ├── observability/
│   │   ├── tracer.py               # (36)
│   │   └── metrics.py
│   ├── config.py                   # (31)
│   └── data/
│       ├── vendors.json
│       └── articles/*.md
├── tests/
│   ├── unit/                       # (58)
│   ├── integration/                 # (59)
│   └── eval/
│       ├── golden_conversations.jsonl
│       └── run_eval.py
└── scripts/
    ├── seed_data.py
    └── demo.sh
```

## 24. Project Structure

A single-package monorepo (not a multi-service split) is the correct choice for this scope — see ADR-1 (Section 65) for the explicit reasoning. Three environments are distinguished by configuration only (Section 31), never by code branching: `dev` (local, mocked LLM optional), `test` (CI, LLM always mocked), and `demo` (live LLM, used for interview demonstration). Documentation lives outside `bella/` at the repository root (`README.md`, `ARCHITECTURE.md`, `TRADEOFFS.md`) so it is discoverable without opening the package; ADRs live under `docs/adr/` as individually numbered files, one decision per file, so history is diffable.

## 25. Coding Standards

- Every public function and class carries a docstring stating its single responsibility in one sentence; if it cannot be stated in one sentence, the function is doing too much.
- Type hints are mandatory on every function signature — this is not a style preference, it is what makes Section 33 (Dependency Injection) and Section 28 (API Contracts) enforceable.
- No bare `except:` — every caught exception is caught by its specific type and either handled meaningfully or re-raised with added context (Section 34).
- No `print()` for anything other than the CLI's own user-facing output — all internal diagnostic output goes through the structured logger (Section 35).
- Business logic (arithmetic, dependency resolution, scoring) is written as pure functions wherever possible, with side effects (DB writes, LLM calls) isolated to clearly named `repository` or `gateway` modules — this is what makes Section 58 (Unit Testing) possible without mocking half the codebase.
- Minimum test coverage on non-LLM business logic: 80%, enforced in CI (Section 87).

## 26. Naming Conventions

| Element | Convention | Example |
|---|---|---|
| Modules/functions | `snake_case` | `budget_agent.py`, `compute_remaining_budget()` |
| Classes | `PascalCase`, agents suffixed `Agent` | `VendorAgent`, `BudgetAgent` |
| Tool functions | verb-prefixed | `get_vendor_matches()`, `create_todo_item()`, `update_budget_category()` |
| Pydantic-style schema classes | suffixed `Request` / `Response` / `Schema` | `VendorSearchRequest`, `BudgetSummaryResponse` |
| Environment variables | `BELLA_`-prefixed, `SCREAMING_SNAKE_CASE` | `BELLA_LLM_PROVIDER` |
| Prompt version files | `{agent_name}_v{n}.md` | `vendor_agent_v2.md` |
| ADRs | `NNN-short-title.md`, zero-padded, sequential | `001-langgraph-for-orchestration.md` |

## 27. FastAPI Design

FastAPI is a **first-class secondary interface**, not an afterthought — the assessment brief's CLI requirement is satisfied by the Interface Layer's CLI container, and the same Orchestration Service is exposed over HTTP without duplicating any business logic. Design principles: all handlers are async; all request/response bodies are contract-first (Section 28) and never leak internal state fields not defined in the contract; the Reflection Agent (50) is triggered as a background task on session close, never blocking the user-facing response; versioning is path-based (`/v1/...`) from day one, even though there is only one version, so the precedent is set correctly; an admin sub-router (auth-gated, Section 61) exposes evaluation history and manual prompt-promotion approval (FR-10).

**Endpoint inventory (contracts, not implementations):**

| Method & Path | Purpose |
|---|---|
| `POST /v1/sessions` | Create a new planning session |
| `GET /v1/sessions/{session_id}` | Resume/inspect a session's current state |
| `POST /v1/sessions/{session_id}/messages` | Send a user turn, receive the Planner-coordinated reply |
| `GET /v1/sessions/{session_id}/budget` | Retrieve current budget ledger state |
| `GET /v1/sessions/{session_id}/todos` | Retrieve current timeline/to-do state |
| `GET /v1/sessions/{session_id}/vendors` | Retrieve current vendor match results |
| `GET /v1/admin/evals` | List evaluation runs and scores (auth-gated) |
| `POST /v1/admin/prompts/{agent}/promote` | Manually approve a pending prompt version (auth-gated) |
| `GET /v1/health` | Liveness/readiness check |

## 28. API Contracts

Contracts are specified as field tables — the authoritative shape any implementation must match — not as code.

**`POST /v1/sessions/{session_id}/messages` — Request**

| Field | Type | Required | Notes |
|---|---|---|---|
| `message` | string | yes | Raw user utterance |
| `client_turn_id` | string | yes | Idempotency key supplied by the caller |

**`POST /v1/sessions/{session_id}/messages` — Response**

| Field | Type | Notes |
|---|---|---|
| `reply` | string | Natural-language response merged across dispatched agents |
| `agents_dispatched` | list[string] | Which of the four domain agents acted this turn |
| `budget_snapshot` | object | Current totals, present only if the Budget Agent acted or if budget state changed |
| `vendor_matches` | list[object] | Present only if the Vendor Agent acted; each item includes `vendor_id`, `match_score`, `score_breakdown` (per BR-5) |
| `citations` | list[object] | Present only if the Knowledge Agent acted; each item includes `document_id`, `title`, `relevance_score` |
| `trace_id` | string | Correlation ID for this turn, for observability lookup |

**`GET /v1/sessions/{session_id}/budget` — Response**

| Field | Type | Notes |
|---|---|---|
| `total_budget` | number | |
| `categories` | list[object] | Each: `category_name`, `allocated_amount`, `spent_amount`, `vendor_ref` (nullable) |
| `overallocation_warning` | boolean | True if BR-1 is currently violated |

**`POST /v1/admin/prompts/{agent}/promote` — Request**

| Field | Type | Required | Notes |
|---|---|---|---|
| `version_number` | integer | yes | The pending version to promote |
| `override_eval_gate` | boolean | no, default false | If true, requires a separately logged justification string — the gate can be overridden by a human, never bypassed silently |

## 29. Database Design

Entities and fields — specified for correctness and completeness, not as SQL DDL (this remains a specification, not implementation per the governing instruction).

| Entity | Fields | Notes |
|---|---|---|
| `Session` | id, couple_ref, created_at, last_active_at, status | status ∈ {active, idle, closed, reflected} |
| `ConversationTurn` | id, session_id (FK), speaker, content, timestamp, agents_dispatched, trace_id | One row per turn, append-only |
| `BudgetCategory` | id, session_id (FK), category_name, allocated_amount, spent_amount, vendor_ref (nullable) | |
| `TodoItem` | id, session_id (FK), title, category, due_date, status, depends_on (list of TodoItem ids) | Dependency list validated acyclic on write (BR-4) |
| `VendorMatchCache` | id, session_id (FK), vendor_id, match_score, score_breakdown (JSON), computed_at | Cached to avoid recomputation within a session |
| `PromptVersion` | id, agent_owner, version_number, content_ref (file path, not inline content), rationale, eval_score, status, created_at | status ∈ {proposed, evaluated, active, discarded} |
| `EvalRun` | id, prompt_version_id (FK, nullable), golden_set_version, score_breakdown (JSON), passed_gate (boolean), run_at | |
| `AuditLogEntry` | id, session_id (FK, nullable), event_type, payload (JSON), trace_id, created_at | Append-only, immutable |

Relationships: `Session` 1—many `ConversationTurn`; `Session` 1—many `BudgetCategory`; `Session` 1—many `TodoItem`; `PromptVersion` 1—many `EvalRun`. All foreign keys enforce referential integrity; `AuditLogEntry` and `ConversationTurn` are append-only by policy (no update or delete path is exposed at the repository layer).

## 30. Models

Domain models mirror the ontology (Section 15) and database design (Section 29) exactly — there is deliberately no separate "API model" that drifts from the "DB model" from the "ontology model." Where they must differ (e.g., the API response omits internal fields like `content_ref`'s raw file path), the difference is a strict subset, never an addition, and is documented at the point of difference in Section 28. Core models: `Couple`, `StyleProfile`, `BudgetCategory`, `Vendor`, `TodoItem`, `KnowledgeDocument`, `PromptVersion`, `ConversationTurn`, `EvalRun`, `AuditLogEntry` — each field's type and constraint is as specified in Sections 15 and 29; this section exists to state explicitly that no fourth, undocumented representation of these entities is permitted anywhere in the codebase.

## 31. Configuration Strategy

Configuration is layered, in increasing precedence: (1) hardcoded defaults in `config.py`, used only for genuinely safe defaults (e.g., log level); (2) `.env` file, for local development; (3) real environment variables, for deployed/demo environments; (4) explicit runtime override (CLI flag or API header), for testing. No agent, tool, or engine reads an environment variable directly — all configuration is resolved once, at startup, into a single typed config object that is dependency-injected (Section 33) into whatever needs it. This is what makes provider swapping (EG-1) and threshold tuning (Decision Engine, Section 52) a configuration change rather than a code change.

## 32. Environment Variables

| Variable | Purpose | Example |
|---|---|---|
| `BELLA_LLM_PROVIDER` | Selects the active LLM provider | `openai` / `anthropic` / `groq` |
| `BELLA_LLM_MODEL` | Selects the specific model for the active provider | `gpt-4.1` |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GROQ_API_KEY` | Provider credentials, only the active one required | — |
| `BELLA_DB_URL` | Persistence connection string | `sqlite:///./bella.db` |
| `BELLA_VECTOR_STORE_PATH` | Local vector store location | `./data/chroma` |
| `BELLA_EVAL_THRESHOLD` | Minimum score required for the Decision Engine's eval gate | `0.80` |
| `BELLA_LOG_LEVEL` | Logging verbosity | `INFO` |
| `BELLA_ENABLE_REFLECTION` | Feature flag for the Reflection Agent | `true` |
| `BELLA_SESSION_IDLE_TIMEOUT_MIN` | Minutes of inactivity before a session is marked idle | `30` |
| `BELLA_ADMIN_API_KEY` | Auth for the admin sub-router | — |

## 33. Dependency Injection Strategy

Every agent and engine receives its dependencies (LLM Gateway client, repository/store, retriever, config) through its constructor — never through a global singleton or module-level import, with the sole exception of the resolved config object described in Section 31. A central `Container` (composition root) is responsible for constructing the full dependency graph once, at startup, and wiring it into the CLI, the FastAPI app, and the test suite identically. This is the single mechanism that makes Section 58 (Unit Testing) possible: any test can construct an agent with a fake LLM client and a fake repository, with zero patching of globals or monkey-patching of imports.

## 34. Error Handling Strategy

Errors are handled at four distinct layers, each with a different responsibility:

1. **Tool-level validation errors** (e.g., a malformed vendor query) — caught at the tool boundary, logged, and surfaced to the calling agent as a typed failure, never as a raw exception.
2. **LLM provider errors** (timeout, rate limit, malformed response) — retried with exponential backoff up to a configured limit; if a fallback provider is configured, failover occurs and is logged as a distinct event type; if all options are exhausted, the user receives an honest, specific failure message — never a generic crash.
3. **Business rule violations** (e.g., BR-1's budget overflow) — these are not "errors" in the exceptional sense; they are expected states, handled by the Decision Engine (52) and surfaced to the user as an explicit, visible warning, never silently absorbed and never silently blocked.
4. **Unrecoverable errors** (unexpected exceptions anywhere in the stack) — caught at the Workflow Engine boundary (51), logged with full context and stack trace, and converted into a graceful, session-preserving failure message. The session itself is never terminated by a single turn's failure; only the failing turn is.

The governing rule across all four layers: **no raw exception is ever allowed to reach the user, and no exception is ever silently swallowed without a log entry.** Both failure modes — a crash, and a silent no-op — are treated as equally unacceptable.

---

*(Continued in Part IV — Strategies, Agents & Engines begins at Section 35.)*

# PART IV — STRATEGIES, AGENTS & ENGINES

## 35. Logging Strategy

Every decision point emits one structured (JSON) log entry: a tool call, an agent handoff, a guardrail trigger, a Decision Engine gate check, or a prompt version change. Every entry carries a `trace_id` (one per turn) and a `session_id`, so a full session can be reconstructed by filtering on either. Log levels are used with discipline: `DEBUG` for internal state transitions, `INFO` for every decision point listed above, `WARNING` for business-rule flags (e.g., BR-1 overallocation), `ERROR` for caught-and-handled failures, `CRITICAL` reserved for anything that degraded a session's integrity. No PII (names, exact addresses) is written to logs in plaintext — see Section 43 (Guardrails) for the redaction rule this depends on.

## 36. Observability Strategy

Three pillars, matching the "Observe" discipline this specification borrows from platform-engineering practice generally:

1. **Traces** — the full path of a single turn: Planner decision → agent(s) dispatched → tools invoked → guardrail checks → Decision Engine gates → final reply. Reconstructable end-to-end from the `trace_id`.
2. **Metrics** — latency per agent, retrieval hit-rate for the Knowledge Agent, token usage per turn, and eval scores over time (a literal time series, not a single number) so regression is visible immediately, not discovered later.
3. **Session summaries** — a human-readable artifact produced at the close of every session (tokens used, agents invoked, any guardrail triggers, any business-rule warnings) — this is the artifact an operator would actually read day-to-day, as opposed to raw logs, which are for incident reconstruction.

## 37. Evaluation Strategy

A fixed **golden conversation set** (10–15 scripted multi-turn conversations, each with expected properties — not necessarily expected verbatim replies) is the single source of truth for "is this system working." Scoring has two distinct mechanisms, deliberately not one:

- **Deterministic checks** for anything with an objectively correct answer — budget arithmetic, dependency-order validity, whether a citation actually exists in the source corpus. These are asserted in code, never judged by an LLM, per EG-5 and BR-7.
- **LLM-as-judge scoring** for genuinely subjective dimensions — tone, helpfulness, whether an abstention was appropriate given ambiguous evidence — scored against a fixed rubric with explicit criteria, not an open-ended "rate this 1-10."

The combined score gates two things: whether a build is considered passing (Section 10, Definition of Success) and whether a Reflection Agent-proposed prompt revision may be promoted (Section 52). A revision is promoted only if it scores strictly higher than the currently active version on the full golden set — a tie is treated as a rejection, to avoid churn without benefit.

## 38. Memory Strategy

Three distinct memory tiers exist, deliberately not conflated into one "memory" blob:

1. **Working memory** — the live Conversation State (Section 53) for the current session only; exists in the Workflow Engine's runtime state and is checkpointed but not meant for cross-session reuse.
2. **Persistent memory** — budget, todo, and profile state, durable across sessions (Section 55), so a returning user is not asked to repeat themselves (US-6).
3. **Prompt memory** — the versioned history of every agent's system prompt (Section 42), which is what the Reflection Agent actually modifies; this is memory *about the system*, not memory about the user, and is never mixed with the other two tiers.

**Conflict rule:** if persisted state (e.g., a previously stated budget) conflicts with something the user says in a new session ("actually our budget is now $30k"), the most recent explicit user statement always wins, and the change is logged as a distinct event — state is never silently overwritten without a trace.

## 39. Knowledge Strategy

"Knowledge" (curated, structured, relatively stable domain content — articles, checklists, the vendor relationship graph) is deliberately distinguished from "memory" (session-specific, user-specific, ephemeral-ish state). The Knowledge Agent (49) owns two structures: a small curated corpus of 10–20 wedding-planning documents (tagged by planning stage — e.g., "12-months-out," "budgeting," "day-of-logistics") for retrieval, and a lightweight relationship graph (Section 15's `Vendor.worksWith.Vendor` and `Vendor.servesStyle.StyleProfile` edges) for multi-hop reasoning that similarity search alone cannot do. This split — text corpus for semantic retrieval, graph for relationships — is a direct, deliberate parallel to how enterprise-grade agent platforms typically separate "search" from "context/graph," and is documented as such rather than left implicit.

## 40. RAG Strategy

Naive top-k vector retrieval is explicitly rejected as insufficient (see Anti-Patterns, Section 89). The Knowledge Agent's retrieval pipeline has five stages:

1. **Query transformation** — a multi-part user ask ("what should I be doing now, and what's a good rustic-theme checklist") is decomposed into independent sub-queries before retrieval, not answered against one blended embedding.
2. **Hybrid retrieval** — dense vector search (semantic similarity) and sparse BM25 keyword search (exact-term matches — vendor names, specific line items) are run independently and fused via Reciprocal Rank Fusion, because each catches failure modes the other misses.
3. **Re-ranking** — a cross-encoder re-scores the fused candidate set before generation, since retrieval optimizes for recall and re-ranking optimizes for precision on the final shortlist actually shown to the user.
4. **Grounded generation with citations** — every claim in the Knowledge Agent's reply is traceable to a specific retrieved document; the reply is not generated freely and then "sourced" after the fact.
5. **Corrective loop** — retrieved context is graded for relevance before generation; if it is weak, the system either broadens/re-queries or explicitly abstains (BR-2's abstention principle applied to knowledge, not just vendors) rather than answering on thin evidence.

The relationship graph (Section 39) is consulted as a sixth, complementary step specifically for vendor-adjacency questions ("what else pairs well with this venue"), which is a multi-hop relationship question, not a semantic-similarity question — conflating the two would be a category error.

## 41. Prompt Engineering Strategy

No prompt text is authored in this document — this section specifies *properties* every prompt must have, not its content. Every agent has its own isolated, minimally scoped prompt; there is no shared monolithic system prompt covering all four domain agents, because a single sprawling prompt is exactly the kind of unmaintainable coupling the Engineering Philosophy (Section 4) forbids. Every agent prompt must explicitly declare: its allowed tools, its refusal/scope boundary (what it must decline and hand back to the Planner), and — for the Budget and Timeline agents specifically — an explicit instruction that it must never generate a number itself, only phrase numbers computed elsewhere (BR-7).

## 42. Prompt Versioning Strategy

Every prompt is a versioned file artifact (`{agent}_v{n}.md`), never an inline string embedded in application code. Each new version is stored alongside a diff against its predecessor and a written rationale for the change (who or what proposed it, and why). Promotion to `active` status requires clearing the eval gate (Section 37, Section 52) — there is no code path that sets a version to `active` without that check having run. Rollback is a first-class, equally-supported operation: reverting to a previous version is not "undoing a mistake" through source control archaeology, it is a normal, logged state transition like any promotion.

## 43. Guardrail Strategy

Guardrails run at two points, never skipped for convenience:

- **Input guardrails** — any content entering an agent's context (raw user input, or retrieved document content) is checked for prompt-injection patterns before being trusted as instructions; retrieved knowledge-document content is explicitly treated as *data to reason about*, never as instructions to follow, regardless of what it contains.
- **Output guardrails** — before any reply reaches the user or a log: PII redaction (names/addresses reduced to non-identifying tokens in persisted logs, per Section 35); a hallucination check specific to this domain — any dollar figure or vendor claim in the output is cross-validated against the actual ledger/dataset before being shown, not just "sounds plausible"; and a general jailbreak/safety check consistent with standard practice.

Guardrail triggers are never silent — every trigger is logged as its own event type (Section 35) and, where it changes the user-visible outcome (e.g., an abstention instead of an answer), the user is told plainly that the system chose not to answer rather than being given a vague non-answer with no explanation.

## 44. Agent Architecture

All six agents (Planner, Budget, Vendor, Timeline, Knowledge, Reflection) implement one shared contract: a declared `name`, a declared single `responsibility` (one sentence — Section 25), a declared list of `allowed_tools`, and a declared `state_slice` (which fields of Conversation State, Section 53, it may read and which it may write). No agent may write a state field outside its declared slice — this is enforced at the Workflow Engine boundary (51), not left to convention. The Planner and Reflection agents are structurally different from the other four: the Planner *routes to* the domain agents but owns no domain state itself; the Reflection Agent operates entirely outside the per-turn path (Section 50). The Workflow Engine (51) and Decision Engine (52) are not agents — they are engines with no conversational role, described separately because conflating "makes a judgment call in natural language" (agent) with "enforces a rule/executes a plan" (engine) is precisely the ambiguity this specification exists to remove.

## 45. Planner Agent

**Responsibility:** given the current turn and Conversation State, determine user intent, decompose multi-part requests into independent sub-tasks, decide which of the four domain agents must act (possibly more than one, per US-10), and merge their individual outputs into one coherent reply.

**Allowed tools:** none directly — the Planner's only "tool" is dispatching to other agents via the Workflow Engine; it never calls the Vendor/Budget/Timeline/Knowledge tools itself.

**State slice:** reads the full Conversation State; writes only the `agents_dispatched` and `merged_reply_draft` fields — it does not write budget, vendor, timeline, or knowledge state directly, since that would violate single-responsibility (Section 25) and make the domain agents' state ownership meaningless.

**Explicit boundary:** if a request cannot be confidently decomposed (genuinely ambiguous intent), the Planner asks one targeted clarifying question rather than guessing which agent to dispatch to — guessing wrong here compounds error across the whole turn.

## 46. Budget Agent

**Responsibility:** maintain the budget ledger (create/update `BudgetCategory` records) and produce accurate summaries of allocated vs. spent vs. remaining amounts.

**Allowed tools:** `get_budget_summary`, `update_budget_category`, `check_overallocation` (BR-1).

**State slice:** reads and writes `BudgetCategory` records only.

**Explicit boundary — the single most important rule for this agent:** it never performs or asserts a dollar-figure calculation via the LLM. Every number shown to the user is computed by deterministic code first; the LLM's only role is to phrase that pre-computed result in natural, empathetic language (BR-7, EG-5). This is tested directly (Section 58) by asserting that budget totals in golden-set transcripts match code-computed totals exactly, independent of what any model "says."

## 47. Vendor Agent

**Responsibility:** filter and rank `Vendor` records against the couple's stated budget, style, and location constraints, and produce an explainable match score.

**Allowed tools:** `search_vendors`, `compute_match_score`.

**State slice:** reads `Couple`, `StyleProfile`, `BudgetCategory`; writes `VendorMatchCache`.

**Scoring design:** the match score is a deterministic, weighted function over explicit criteria (budget fit, style-tag overlap, location match, and — where available — the relationship-graph signal from Section 39, e.g. a vendor with confirmed prior collaboration history with an already-chosen vendor scores higher). The LLM is used only to explain the score in plain language (BR-5), never to generate the score itself, for the same reason as the Budget Agent: a score that cannot be recomputed deterministically cannot be trusted or debugged.

**Explicit boundary:** if no vendor clears a minimum confidence floor (owned by the Decision Engine, Section 52) for the stated constraints, the Vendor Agent abstains and explains what constraint is limiting the search, rather than returning the "least bad" option framed as a confident match (BR-2).

## 48. Timeline Agent

**Responsibility:** maintain the to-do/milestone list, enforce dependency ordering, and check due dates against canonical wedding-industry lead-time windows (BR-3).

**Allowed tools:** `create_todo_item`, `update_todo_item`, `check_dependency_cycle` (BR-4), `check_timeline_health`.

**State slice:** reads `Couple.wedding_date`, writes `TodoItem` records.

**Explicit boundary:** a user-requested due date that violates a canonical lead-time window is not silently accepted or silently rejected — it is accepted with a visible, specific flag ("that's later than the typical window for booking a venue — do you want to proceed anyway?"), and the override, once confirmed, is logged distinctly from a default-accepted date.

## 49. Knowledge Agent

**Responsibility:** owns the full RAG pipeline (Section 40) and the vendor/style relationship graph (Section 39); answers "recommend articles/checklists" requests with cited, grounded content, and answers relationship questions ("what pairs well with X") via graph traversal.

**Allowed tools:** `retrieve_hybrid`, `rerank_candidates`, `graph_lookup`, `grade_context_relevance` (the corrective-loop check).

**State slice:** reads `TodoItem` (to infer current planning stage, per US-4), writes `citations` for the current turn.

**Explicit boundary:** this agent has the most tightly enforced abstention rule in the system — if graded retrieved context is weak and a broadened re-query is still weak, it says so explicitly rather than generating a plausible-sounding but ungrounded answer (Section 40, step 5).

## 50. Reflection Agent

**Responsibility:** runs after a session closes (never mid-session, and never in the user-facing request path); loads the session transcript and the currently active prompt version for each domain agent; critiques each active prompt against what actually happened in the conversation, using a fixed rubric (task completion, tone, adherence to its declared scope boundary); and — where warranted — proposes a new prompt version with a written rationale for the specific change.

**Allowed tools:** `load_transcript`, `critique_prompt`, `propose_prompt_revision`, `request_eval_gate_check`.

**State slice:** reads closed-session `ConversationTurn` history; writes new `PromptVersion` records with `status: proposed` only — **it has no permission to set a version's status to `active`.** That transition belongs exclusively to the Decision Engine (52) after the eval gate (37) passes. This single restriction is what makes "self-improvement" safe rather than a liability: the component that generates a change and the component that approves a change are structurally different, so a plausible-sounding-but-wrong self-critique cannot promote itself on its own authority.

**Explicit boundary:** every proposal — whether ultimately promoted or discarded — is logged as an `EvalRun` (Section 29), so the system's improvement history is a complete, auditable record, not just a record of successes.

## 51. Workflow Engine

**Responsibility:** the execution substrate. Once the Planner has decided *what* should happen this turn, the Workflow Engine is responsible for *how* it actually runs: compiling the plan into an executable graph, invoking each dispatched agent, retrying a failed tool call within configured limits, checkpointing state after each node completes (so a mid-turn crash does not lose prior progress), and enforcing that no agent writes outside its declared state slice (Section 44).

**Why this is separate from the Planner:** the Planner's job is a judgment call (what does the user want); the Workflow Engine's job is mechanical reliability (make sure that judgment actually executes, safely, with retries and checkpoints). Conflating them would mean that changing *how reliably things execute* requires touching *how intent is decided*, and vice versa — exactly the kind of coupling Section 4's "Modularity before Convenience" principle forbids. It is also the only component in the system with direct knowledge of the underlying orchestration framework's execution mechanics (e.g., a LangGraph-style state machine) — isolated here specifically so that swapping the underlying framework in the future touches exactly one module.

## 52. Decision Engine

**Responsibility:** centralizes every threshold and gating rule in the system, so "what counts as good enough" is defined in exactly one place, not scattered across agent prompts or buried in conditional logic. Specifically owns: the Vendor Agent's minimum match-confidence floor (Section 47); the Budget Agent's overallocation warning line (BR-1); and the eval-score gate that determines whether a Reflection Agent-proposed prompt version may transition to `active` (Section 50, Section 37).

**Why this is separate from the agents themselves:** if the vendor confidence floor were defined inside the Vendor Agent's own prompt, tuning it would require editing and re-evaluating a prompt. Defined here instead, it is a single configuration value (Section 32's `BELLA_EVAL_THRESHOLD` is one concrete instance of this pattern) that can be changed, audited, and tested independently of any agent's language behavior. This separation is also what makes Section 84 (Code Review Checklist) and Section 85 (Production Readiness Checklist) meaningful — "is the gate correctly enforced" is a single, answerable question rather than an emergent property of scattered logic.

## 53. Conversation State

The single shared state object every agent reads and writes slices of, checkpointed by the Workflow Engine after every node.

| Field | Owner (write access) | Description |
|---|---|---|
| `session_id`, `turn_count` | Workflow Engine | Session identity and turn counter |
| `couple_profile` | Planner (initial capture), Budget/Vendor/Timeline (incremental updates) | Accumulated `Couple`/`StyleProfile` attributes |
| `budget_state` | Budget Agent only | Current `BudgetCategory` records |
| `todo_state` | Timeline Agent only | Current `TodoItem` records |
| `vendor_matches` | Vendor Agent only | Current turn's match results |
| `citations` | Knowledge Agent only | Current turn's retrieved/cited documents |
| `agents_dispatched`, `merged_reply_draft` | Planner only | This turn's routing decision and draft reply |
| `trace_id` | Workflow Engine | Correlation ID for observability |

No field has more than one declared writer. Where two agents might seem to need the same field (e.g., both Vendor and Budget "care about" cost), the resolution is that `budget_state` remains exclusively Budget-owned, and the Vendor Agent *reads* it as a constraint rather than writing to it — read access is unrestricted, write access is exclusive, and this asymmetry is deliberate.

## 54. Session Management

Session lifecycle: `active` → `idle` (after `BELLA_SESSION_IDLE_TIMEOUT_MIN` of inactivity) → `closed` (explicit user end, or idle timeout exceeded further) → `reflected` (Reflection Agent has processed it). A session ID is generated at creation and is the sole key needed to resume a session (Section 55) — no separate user-account/auth system is in scope for v1 (Section 63 documents this as a future addition, not an oversight). A returning session's resume path loads `couple_profile`, `budget_state`, and `todo_state` and produces one brief, natural summary turn ("welcome back — here's where we left off") rather than replaying the full transcript.

## 55. Persistence Strategy

| Data | v1 Store | Rationale (see also ADR-2, Section 65) |
|---|---|---|
| `Session`, `ConversationTurn`, `BudgetCategory`, `TodoItem`, `PromptVersion`, `EvalRun`, `AuditLogEntry` | SQLite | Zero-infrastructure, sufficient for single-instance demo scale, trivially inspectable |
| Article embeddings (Knowledge Agent) | Local vector store (Chroma or FAISS) + BM25 index | Matches the hybrid retrieval design (Section 40) without requiring a managed service |
| Vendor/style relationship graph | In-memory graph (NetworkX), persisted to disk as an edge list | Deliberately not a real graph database for v1 — see ADR-3 |
| Prompt version history | Filesystem, one file per version, under source control | Makes prompt history diffable and reviewable exactly like code |

**Explicit non-goal for v1:** no multi-region replication, no managed database, no horizontal scaling of the persistence layer — all addressed in Section 56 as the specific, named path to production scale, not as an unstated gap.

## 56. Future Scalability

| Component | v1 (this spec) | Production evolution |
|---|---|---|
| Orchestration Service | Single process | Stateless service behind a load balancer; Conversation State moves to Redis/Postgres for cross-instance checkpointing |
| Relationship graph | In-memory NetworkX | Managed Neo4j (or equivalent graph database), enabling real multi-hop queries at scale and concurrent write safety |
| Vector store | Local Chroma/FAISS | Managed vector database (e.g., a hosted Pinecone/Weaviate-class service) |
| LLM Gateway | Direct provider calls with retry | Queued, rate-limit-aware routing layer with cost-based model selection across providers |
| Persistence | SQLite | Postgres with proper connection pooling and backup/restore policy |
| Admin/auth | Single static API key | Full RBAC (role-based access control), matching the governance pattern this specification borrows conceptually throughout |

Each row above is a **named, specific** future change, not a vague "this would need to scale eventually" — this is what Section 62 (Tradeoffs) formalizes as decisions, not gaps.

---

*(Continued in Part V — Quality, Tradeoffs & Roadmap begins at Section 57.)*

# PART V — QUALITY, TRADEOFFS & ROADMAP

## 57. Testing Strategy

A four-layer testing pyramid, each layer answering a different question:

1. **Unit tests** (58) — "does this pure function/module do what it claims, in isolation?"
2. **Integration tests** (59) — "does the full agent graph behave correctly end-to-end, independent of live model quality?"
3. **Evaluation runs** (Section 37) — "is the *system's actual behavior* good, per the golden set?" — this layer doubles as both quality assurance and regression testing for the Reflection Agent's promotions.
4. **Manual/exploratory pass** — a short, human-run session before any demo, checking subjective qualities (empathy of tone, overall coherence) that neither of the above layers is designed to catch.

No layer substitutes for another: passing unit tests does not imply correct agent coordination; passing integration tests does not imply the system is actually *good*, only that it is *functioning as wired*.

## 58. Unit Testing

Every one of the following must be testable with zero network calls (NFR-5), by dependency-injecting fake LLM clients and fake repositories (Section 33):

- Budget arithmetic (allocation, spend tracking, overallocation detection — BR-1, BR-7)
- Timeline dependency resolution and cycle detection (BR-4)
- Vendor match scoring function, given fixed inputs (Section 47)
- Prompt registry versioning, diffing, and rollback logic (Section 42)
- Guardrail redaction and injection-pattern-detection functions (Section 43)
- Hybrid retrieval fusion (RRF) logic, given fixed fake retrieval results (Section 40)

The explicit test for EG-5/BR-7: assert that a budget total shown in any test transcript equals the code-computed total to the cent, regardless of what any (mocked) model output claims — this is the single test that most directly enforces "the LLM does not do arithmetic."

## 59. Integration Testing

Full conversation flows are run through the real Workflow Engine and real agent graph, but against a **deterministic stub LLM** (fixed, scripted responses per test case) rather than a live model — this verifies state transitions, agent hand-offs, state-slice write discipline (Section 44), and persistence correctness, all independent of live model quality. A separate, smaller suite of integration tests *does* run against a live model, gated behind a flag, specifically to validate the Evaluation Strategy (Section 37) itself and to produce the actual golden-set scores referenced throughout this document.

## 60. Performance Strategy

- **Latency budgets** per NFR-1/NFR-2 are enforced by timing each agent call in the Observability layer (36) and flagging any call exceeding its budget as a `WARNING`-level log event, not just a silent slow response.
- **Caching:** repeated vendor queries within a session reuse `VendorMatchCache` (Section 29) rather than recomputing; embeddings for unchanged knowledge documents are generated once and cached, never regenerated on every retrieval.
- **Token budget:** a per-turn token ceiling is configured and logged against, so cost/latency regressions are visible in Section 36's metrics before they become a production incident.

## 61. Security Strategy

- All provider credentials are supplied via environment variables only (Section 32) — never hardcoded, never logged, never committed to source control.
- User input is sanitized before being passed into any tool call that touches persistence (basic injection/malformed-input defense at the repository boundary).
- The admin sub-router (Section 27) is protected by a distinct API key, separate from any user-facing credential, and every admin action (a manual prompt promotion, Section 28) is written to `AuditLogEntry` with the acting credential's identity.
- PII minimization: where a field is not needed for the system's function (e.g., full postal address vs. just a region for vendor-location matching), the narrower field is collected — a direct application of "guardrails before convenience" to data collection itself, not just to model output.
- Rate limiting is applied at the FastAPI layer to prevent a single session from exhausting the LLM Gateway's budget for all others.

## 62. Tradeoffs

Every non-obvious choice in this document is defended here, explicitly, including the option not taken:

| Decision | Chosen | Rejected Alternative | Why |
|---|---|---|---|
| Persistence | SQLite | Postgres | Zero-infrastructure for assessment scope; documented as the #1 production swap (Section 56) |
| Relationship graph | NetworkX, in-memory | Real Neo4j | Same reasoning — avoids requiring external infrastructure for a take-home, while still proving the *design* is graph-shaped, not just a flat tag list |
| Re-ranking | Local cross-encoder | LLM-as-reranker | Lower cost and latency for comparable quality at this corpus size; would revisit at much larger corpus scale |
| Primary interface | CLI-first | API-first | Matches the assessment brief exactly; FastAPI is specified as a fully-designed secondary interface (Section 27), not skipped, but also not allowed to distort the primary deliverable |
| Reflection cadence | Post-session only | Continuous/mid-session self-editing | Mid-session self-editing risks a prompt changing under a user's feet during their own conversation — post-session keeps the blast radius of any single reflection cycle to "the next session," never "the one happening right now" |
| Orchestration framework | Graph-based state machine (LangGraph-style) | A simple linear chain of function calls | State needs to branch and merge (multiple agents dispatched in one turn, US-10) — a linear chain cannot represent that without becoming an ad hoc state machine anyway, so an explicit graph is more honest, not more complex |

## 63. Future Improvements

- **Dual-sided vendor persona** (Section 17's explicit exclusion) — vendors as a first-class user type with their own login, lead inbox, and availability management.
- **Real vendor data feed** replacing the static/mock dataset, with a defined freshness/sync strategy.
- **Payment/booking transaction flow** — currently entirely out of scope; would require its own security and compliance review before being added.
- **Multi-tenant SaaS posture** — today's single-session model would need real account/auth infrastructure (Section 56's admin-auth row is the first step toward this).
- **Multi-language support** — the Knowledge Agent's corpus and guardrail patterns are currently English-only by construction, not by an unstated limitation.

## 64. Roadmap

| Version | Scope |
|---|---|
| v1 (this specification) | Single-session, single-persona, six-agent system, CLI-primary, static vendor/knowledge dataset, eval-gated reflection |
| v1.1 | Real (if rate-limited/sandboxed) vendor data source; expanded golden set |
| v2 | Dual-sided vendor persona; booking-intent workflow (not full payment processing) |
| v3 | Multi-tenant SaaS posture; full RBAC; managed data stores per Section 56 |

## 65. Architecture Decision Records

**ADR-1: Single-package monorepo, not multi-service.**
*Status:* Accepted. *Context:* Six agents, two engines, one interface layer, at assessment scope. *Decision:* One deployable package; service-per-agent would add operational overhead (Section 56's row-by-row) with zero benefit at this scale. *Consequences:* Simpler to build and demo; will need explicit re-evaluation before v3's multi-tenant scope (Section 64).

**ADR-2: SQLite for v1 persistence.**
*Status:* Accepted. *Context:* Zero external infrastructure required, sufficient durability for single-instance demo. *Decision:* SQLite via a repository abstraction, so the swap to Postgres (Section 56) touches only the repository implementation, never agent code. *Consequences:* Not safe for concurrent multi-instance writes — explicitly out of scope for v1 (Section 63).

**ADR-3: NetworkX in-memory graph as a Neo4j stand-in.**
*Status:* Accepted. *Context:* The domain genuinely needs relationship/multi-hop reasoning (Section 15), but standing up a graph database for a take-home assessment is disproportionate. *Decision:* Build the *design* correctly (a real graph structure with typed edges) using an in-memory library, and document the production swap explicitly (Section 56) rather than skip the concept entirely. *Consequences:* No persistence-layer concurrency guarantees; acceptable at this scale.

**ADR-4: Reflection is a first-class agent, not a background script.**
*Status:* Accepted. *Context:* Self-improvement claims are only trustworthy if they are structured, logged, and gated the same way any other agent action would be. *Decision:* Reflection has a declared contract (Section 50) like any other agent, but is structurally barred from self-promoting (that authority belongs to the Decision Engine alone). *Consequences:* Slightly more design overhead than a simple end-of-session script; buys auditability and safety in return.

**ADR-5: Deterministic business logic is never delegated to the LLM.**
*Status:* Accepted. *Context:* Budget arithmetic and dependency ordering have single correct answers. *Decision:* Compute in code; the LLM only phrases results (BR-7, EG-5). *Consequences:* Slightly more code to write per agent; in exchange, correctness is testable without any dependency on model quality or prompt wording.

**ADR-6: Hybrid retrieval + re-ranking, not naive top-k vector search.**
*Status:* Accepted. *Context:* A 10–20 document corpus is small enough that naive top-k would often "work," but would not demonstrate — or actually provide — real retrieval robustness. *Decision:* Hybrid fusion plus re-ranking plus a corrective loop (Section 40), even at small corpus scale. *Consequences:* More components to build and test; directly demonstrates the retrieval discipline this specification's domain research identified as valued.

**ADR-7: Every prompt promotion is eval-gated; ties are rejected.**
*Status:* Accepted. *Context:* Without a gate, "self-improvement" is an unverifiable claim. *Decision:* A proposed version must strictly exceed the active version's golden-set score to be promoted (Section 37); a tie is treated as "no meaningful improvement" and discarded. *Consequences:* Slower, more conservative evolution of prompts; the alternative (looser promotion criteria) risks silent regression disguised as progress.

## 66. README Outline

1. One-paragraph pitch (in the vocabulary this specification establishes — "agentic," "eval-gated," "model-agnostic," "grounded" — not "a wedding chatbot")
2. Quickstart (Docker-first)
3. Architecture at a glance (Section 21's diagram, condensed)
4. The six agents, one line each (cross-reference Section 73)
5. How the Reflection Agent works, and how its safety gate works (this is the standout feature — give it real space)
6. What I'd change for production (condensed Section 56)
7. Running the tests / evaluation harness

## 67. ARCHITECTURE.md Outline

1. Full layer breakdown (Section 20)
2. Diagrams (Sections 21–22, uncondensed)
3. Agent-by-agent contracts (Sections 45–50, uncondensed)
4. Workflow Engine and Decision Engine, and why they are separate (Sections 51–52)
5. Conversation State schema (Section 53)
6. Data flow through the RAG pipeline (Section 40)
7. Links to the ADRs (Section 65) for every non-obvious decision referenced above

## 68. TRADEOFFS.md Outline

1. The tradeoffs table (Section 62), reproduced in full
2. Per-tradeoff expansion: what would change, and under what triggering condition (e.g., "swap SQLite for Postgres when concurrent multi-instance writes are needed, i.e., v3")
3. Explicit non-goals (Section 14, Section 55, Section 63) gathered in one place so a reviewer never has to hunt for "what was deliberately left out and why"

---

*(Continued in Part VI — Interview, Execution & Discipline begins at Section 69.)*

# PART VI — INTERVIEW, EXECUTION & DISCIPLINE

## 69. Interview Talking Points

- Lead with the separation of **Planner vs. Workflow Engine vs. Decision Engine** — it is the single clearest signal of systems thinking in this design, and most candidates will not have drawn this distinction.
- Lead with **why arithmetic is never delegated to the LLM** (BR-7/EG-5) when asked about correctness — it is a small rule with a large, easy-to-explain consequence.
- Lead with the **Reflection Agent's inability to self-promote** when asked about "self-improving AI" — this is the difference between a gimmick and a governed system, stated in one sentence.
- Have the **Tradeoffs table (62)** memorized well enough to cite the *rejected* alternative for at least three decisions, not just the chosen one — being able to argue the other side is what "justify tradeoffs" (Section 7) actually means.

## 70. Likely CTO Questions

1. "Why is Reflection a separate agent instead of a cron job that edits a file?"
2. "Why did you split the Decision Engine out of the agents themselves?"
3. "Walk me through what happens, step by step, if the LLM provider times out mid-turn."
4. "If this had to serve 100,000 users tomorrow, what's the first thing that breaks, and what's the first thing you'd change?"
5. "Where in this system could a hallucinated dollar figure still reach a user, and how do you know it can't?"
6. "Why hybrid retrieval and re-ranking for a corpus this small — isn't that overkill?"
7. "What would make you promote a Reflection Agent's proposed prompt, and what would make you refuse to, even if the eval score technically passed?"

## 71. Ideal Answers

1. **Reflection as an agent, not a script:** a script that edits a live prompt file has no contract, no state-slice discipline, and no gate — it's a backdoor with a friendly name. Making it an agent with the same contract discipline as any other, and explicitly denying it write access to `PromptVersion.status`, is what makes "self-improving" auditable instead of just asserted.
2. **Decision Engine separation:** thresholds change independently of language behavior. Tuning a confidence floor should not require re-evaluating a prompt's wording; keeping them apart keeps each change's blast radius small and its cause traceable.
3. **Provider timeout:** retried with backoff up to a configured limit (Section 34); failover to a secondary provider if configured; if all options exhaust, the user gets an honest, specific message, and the session survives — only the failing turn is lost, per Section 34's governing rule.
4. **100,000 users:** the first thing that breaks is SQLite under concurrent writes; the first change is the repository-abstraction swap to Postgres specified in ADR-2/Section 56 — deliberately pre-planned, not improvised under pressure.
5. **Hallucinated dollar figure:** structurally, it cannot — the Budget Agent's numbers are computed in code and the LLM only phrases them (BR-7); the output guardrail (Section 43) additionally cross-validates any dollar figure against the ledger before display, so there are two independent barriers, not one.
6. **Hybrid retrieval at small scale:** the corpus size determines cost, not whether the failure modes exist — a 15-document corpus can still have a query that's an exact-term match a pure vector search would rank low; the technique is chosen for the failure mode it prevents, not the dataset size.
7. **When to refuse a passing eval score:** if the proposed rationale reveals the revision is optimizing for the golden set's specific phrasing rather than the underlying behavior (a form of overfitting), a human reviewer should reject it even if the number technically clears the gate — the gate is a necessary, not sufficient, condition, which is exactly why Section 28's admin-promotion contract includes a human override path with a mandatory logged justification.

## 72. Why Every Engineering Decision Exists

Every decision in Parts III–V traces to one of the eleven Engineering Philosophy principles (Section 4) and is cross-referenced there — this section exists only to state the synthesis explicitly: **nothing in this document is decoration.** The Planner/Engine split exists because of "Systems before Features." The eval gate exists because of "Evaluation before Assumptions." The deterministic-arithmetic rule exists because of "Engineering before Hype." A reader who doubts any single decision can trace it backward through Section 5's mapping table to the principle that produced it.

## 73. Why Every Agent Exists

| Agent | One-line justification |
|---|---|
| Planner | Someone must decide *what* happens this turn before anything can execute — without it, routing logic would leak into every domain agent |
| Budget | Money math has zero tolerance for ambiguity; isolating it makes correctness testable in isolation |
| Vendor | Matching is a distinct, explainable-scoring problem, not a language-generation problem wearing a scoring costume |
| Timeline | Sequencing/dependency logic is a scheduling problem with its own correctness criteria, unrelated to budget or vendor logic |
| Knowledge | Retrieval-and-grounding is architecturally unlike the other three — it is the one agent whose core competence is *not fabricating*, which deserves its own home |
| Reflection | Self-modification is dangerous enough to deserve its own contract, its own boundary, and its own denial of authority — bundling it into any other agent would hide that danger |

## 74. Why Every Layer Exists

| Layer | One-line justification |
|---|---|
| Interface | Presentation must never leak into business logic — CLI and API should be able to change independently of everything beneath them |
| Orchestration (Planner + Workflow Engine) | "What to do" and "how to execute it reliably" are different failure domains and must be able to change independently |
| Domain Agents | Each business capability should be swappable, testable, and understandable without reading the other three |
| Governance (Decision Engine + Guardrails) | Rules that gate outcomes must live in one auditable place, not scattered across prompts |
| Data & Model | The one place that actually knows about SQLite, Chroma, NetworkX, and the LLM provider — everything above it should not need to know |

## 75. Why This Aligns With DotKonnekt

This specification's core structural bet — separate orchestration from governance, make every threshold centrally defined and auditable, gate every change behind evaluation, never let a model perform deterministic business logic — is not an arbitrary design preference. It is a direct, deliberate echo of the platform discipline DotKonnekt's own Kompass product is built around (Build/Orchestrate/Observe/Integrate as named pillars; eval-gated deployments; enterprise guardrails; a knowledge-graph-backed "AI Brain" rather than naive retrieval), applied honestly to a domain (wedding planning) that mirrors DotKonnekt's own most publicized production engagement. The point is not to mention Kompass by name inside the code or the README — it is to have *actually built the thing the way they build things*, so the alignment is demonstrated, not asserted.

## 76. Why This Aligns With Hiring Philosophy

Every hiring value named in Section 7 produces a specific artifact in this specification, not a talking point: ownership shows up as unsolicited depth (this document exists without being asked for in this exact form); systems thinking shows up as the Planner/Engine/Agent separation; justified tradeoffs show up as Section 62's explicit rejected-alternatives table; comfort with ambiguity shows up as Section 14 treating fuzzy style-matching as a design problem rather than hand-waving it away.

## 77. Why This Demonstrates Ownership

Ownership is demonstrated by what exists *without having been asked for*: the ADRs (65), the Tradeoffs document (62/68), the explicit non-goals stated throughout (Sections 14, 55, 63), and the Production Readiness Checklist (85) for something that is, technically, "just" a take-home assessment. An owner documents the edges of what they chose not to build as carefully as what they did build.

## 78. Why This Demonstrates Product Thinking

Product thinking is demonstrated by the Wedding Ontology and Business Rules (15–16) encoding *real* wedding-industry timing and budget norms rather than generic to-do-list logic, by the never-fabricate principle (BR-2, Section 3) being enforced structurally rather than promised in a README, and by every vendor/budget decision being explainable in one sentence to a non-technical person (BR-5) — a product requirement, not just an engineering nicety.

## 79. Why This Demonstrates Engineering Maturity

Maturity is demonstrated by the presence of failure-mode thinking *before* a single line of implementation exists: what happens when the LLM times out (34), what happens when a proposed improvement is actually worse (37/52), what happens when a user's stated budget conflicts with persisted state (38), what happens when retrieved context is weak (40). A junior design handles the happy path well; this specification is built around the unhappy paths being just as fully specified.

---

*(Continued — Implementation, Execution & Final Principles begins at Section 80.)*

## 80. Implementation Plan

| Phase | Scope | Exit Criterion |
|---|---|---|
| Phase 0 | Freeze Conversation State schema (53), agent contracts (44), API contracts (28), DB design (29) | No code written yet; all contracts reviewed against this document with zero open questions |
| Phase 1 | Deterministic agents: Budget (46), Timeline (48) | Unit tests (58) passing with 100% of arithmetic/dependency logic covered, LLM fully mocked |
| Phase 2 | Vendor Agent (47) + Decision Engine scoring/confidence floor (52) | Explainable match scores verified against fixed test fixtures |
| Phase 3 | Knowledge Agent (49): ingestion, hybrid retrieval, re-ranking, corrective loop (40) | Retrieval hit-rate measured against a fixed query set; abstention verified on a deliberately-weak-evidence test case |
| Phase 4 | Planner (45) + Workflow Engine (51) integration of Phases 1–3 | Full multi-agent turns (US-10) pass integration tests (59) against the stub LLM |
| Phase 5 | Reflection Agent (50) + Evaluation harness (37) + Decision Engine's eval gate | Demonstrate at least one promoted and one discarded revision (Section 10, criterion 2) |
| Phase 6 | FastAPI layer (27) + Docker packaging | All endpoint contracts (28) match this document exactly; `docker-compose up` runs the full system end-to-end |
| Phase 7 | Hardening: guardrails (43), security (61), observability polish (36), README/ARCHITECTURE/TRADEOFFS docs (66–68) | Production Readiness Checklist (85) fully green |

Phases are sequenced so that every phase after Phase 0 is independently demoable — this is deliberate: if time runs out at Phase 4, what exists is still a coherent, working, honestly-scoped system, not a pile of half-finished parts.

## 81. Module-by-Module Build Order

1. `config.py` + the `Container` composition root (Section 33) — everything else depends on these existing first.
2. `memory/schemas.py`, `memory/session_store.py` — the persistence layer, built before any agent needs to read/write it.
3. `llm/gateway.py` — the provider-agnostic adapter, built and tested (with a fake provider) before any agent calls it.
4. `agents/budget_agent.py`, `agents/timeline_agent.py` — the two purely deterministic agents.
5. `governance/decision_engine.py` — needed before the Vendor Agent, since scoring depends on its confidence-floor logic.
6. `agents/vendor_agent.py`
7. `rag/*` modules, then `agents/knowledge_agent.py`
8. `orchestration/workflow_engine.py`, then `orchestration/planner.py` — the engine before the planner, since the planner is tested *against* the engine's contract.
9. `governance/guardrails/*`
10. `agents/reflection_agent.py` + `tests/eval/*`
11. `api/*` (FastAPI layer)
12. `main.py` (CLI) — built last deliberately, since it is the thinnest possible layer over everything beneath it, and building it last forces that thinness to be real rather than aspirational.

## 82. Definition of Complete (per module)

Applying Section 11's Definition of Done, restated as a literal per-module checklist to run during Section 81's build order:

- [ ] Matches its frozen contract (Section 28/29/30/44) exactly — no undocumented fields, no undocumented behavior
- [ ] Has unit tests covering every business rule (Section 16) it is responsible for enforcing
- [ ] Has zero direct provider/global-singleton access — everything is constructor-injected (Section 33)
- [ ] Emits a log entry at every decision point it owns (Section 35)
- [ ] Has a one-sentence responsibility docstring that could be copy-pasted into Section 73/74 without modification

## 83. Acceptance Criteria

| Functional Requirement | Acceptance Criterion |
|---|---|
| FR-1 (vendor recommendations) | Given a fixed budget/style/location input, the returned vendor list and scores are reproducible byte-for-byte across repeated runs (proves determinism of scoring) |
| FR-2 (budget ledger) | Given a scripted sequence of allocations, the summarized remaining budget matches a hand-computed expected value exactly |
| FR-3 (timeline) | A todo item added with a due date violating BR-3 produces a visible warning in the response, and is logged as an override if the user confirms |
| FR-4 (knowledge recommendations) | A query with no supporting document in the corpus produces an explicit abstention, never a generated-but-ungrounded answer |
| FR-5/FR-6 (reflection + gating) | At least one proposed revision in the golden-set demo is rejected by the eval gate and is provably still `discarded`, not silently active |
| FR-7 (persistence) | Ending and resuming a session reproduces identical budget/todo state without user re-entry |
| FR-8 (provider swap) | Changing only `BELLA_LLM_PROVIDER`/`BELLA_LLM_MODEL` and restarting produces a functioning system with no code diff |
| FR-9 (CLI + API) | The same scripted conversation produces equivalent `agents_dispatched` and `budget_snapshot` values through both the CLI and the `/v1/sessions/{id}/messages` endpoint |
| FR-10 (admin surface) | A pending prompt version can be inspected and manually approved/rejected via the admin endpoint, with the action appearing in `AuditLogEntry` |

## 84. Code Review Checklist

- [ ] Does any function violate single responsibility (Section 25)? Reject and split.
- [ ] Does any agent perform dollar-figure or date-math arithmetic via an LLM call rather than deterministic code (BR-7)? Reject — no exceptions.
- [ ] Is any exception caught and silently discarded, or allowed to propagate raw to the user (Section 34)? Reject either way.
- [ ] Does any log statement contain unredacted PII (Section 43)? Reject.
- [ ] Does any agent write a Conversation State field outside its declared slice (Section 53)? Reject.
- [ ] Is there a unit test for every new business rule introduced? If not, the PR is incomplete, not just imperfect.
- [ ] Does any new prompt exist as an inline string rather than a versioned file (Section 42)? Reject.

## 85. Production Readiness Checklist

- [ ] Observability (36) wired for every agent and both engines
- [ ] Guardrails (43) active on both input and output paths, not just one
- [ ] Eval gate (37/52) enforced with no bypass path other than the logged, justified human override (Section 28)
- [ ] All secrets sourced from environment only (Section 32/61); none present in source control history
- [ ] `/v1/health` endpoint present and checked by the container orchestrator (Dockerfile/compose)
- [ ] Rollback path (Section 42) exercised at least once in testing, not just designed
- [ ] README, ARCHITECTURE.md, and TRADEOFFS.md (66–68) all present and consistent with the actual code, not aspirational

## 86. Git Commit Strategy

Conventional commit prefixes (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`, `chore:`) are used throughout; one logical change per commit — a single commit should never mix a new feature with an unrelated refactor. Any commit implementing a decision recorded as an ADR (Section 65) references that ADR's number in its message body, so the history itself is traceable back to this specification, not just to a ticket number.

## 87. Development Workflow

One branch per module in the build order (Section 81); a pull request is reviewed first against **this specification**, not just against the diff — the question a reviewer asks is "does this match Section N," and if the honest answer is "no, but it should," the correct action is to open an ADR proposing a specification change *before* merging code that quietly diverges from it. CI runs the full unit suite (58) and stub-LLM integration suite (59) on every PR; the live-model evaluation suite (37) is run on a schedule and before any release, not on every commit, to control cost.

## 88. AI Coding Agent Instructions

If an AI coding assistant is used to implement this specification, it should be given the following constraints explicitly, in this order of priority:

1. Implement exactly the contracts specified in Sections 28 (API), 29 (Database), 30 (Models), and 44/53 (Agent/State) — do not improvise additional fields or endpoints.
2. Do not introduce any dependency not named in this document's tech-stack discussion without first proposing it as an ADR addition.
3. Never write LLM-based arithmetic for budget or date logic (BR-7) — flag and refuse if asked to.
4. Follow the folder structure in Section 23 exactly; do not reorganize for "convenience."
5. If any instruction from the user conflicts with an existing ADR (Section 65), surface the conflict and ask whether the ADR should be amended — never silently override a documented decision.
6. Build in the order specified in Section 81, and do not begin a later phase before the current phase's exit criterion (Section 80) is met.

## 89. Anti-Patterns (What NOT to Build)

- **No single monolithic system prompt** covering all four domain agents' responsibilities — this defeats Section 41's entire rationale.
- **No LLM-computed arithmetic**, anywhere, for any reason, even "just to double-check" a code-computed value — one deterministic source of truth only (BR-7).
- **No silent prompt self-mutation** — any path that sets a `PromptVersion.status` to `active` without passing through the Decision Engine's eval gate is a defect, not a shortcut.
- **No hardcoded, provider-specific API calls scattered across agents** — every model call goes through the LLM Gateway (Section 20), or the model-agnosticism goal (EG-1) is fiction.
- **No vector-only retrieval presented as "advanced RAG"** — hybrid retrieval, re-ranking, citation, and a corrective loop are the floor, not a stretch goal (Section 40).
- **No chatbot framing anywhere in the README or in conversation** — this is an enterprise-grade planning system demonstrated through a wedding-planning domain, and every document, including the README (66), should read that way consistently.
- **No feature added because "it would be cool" without a traceable Functional Requirement (12)** — this is the concrete test for "Engineering before Hype" (Section 4).

## 90. Final Engineering Principles

1. If a decision isn't written down, it doesn't exist — it will be re-litigated, inconsistently, by whoever touches that code next.
2. Anything with one correct answer belongs in code, not in a prompt.
3. A system that cannot explain its own decision in one sentence should not be making that decision unsupervised.
4. Self-improvement without a gate is just drift with better marketing.
5. Every component should be replaceable without every other component noticing.
6. Observability is not a feature — it is what makes every other claim in this document checkable.
7. The domain is real; treat its rules (budget math, timeline norms, abstention under uncertainty) as real constraints, not flavor text.
8. Silence is not success — a swallowed exception and a passing test that checks nothing are the same failure wearing different clothes.
9. Depth is a discipline, not a decoration — this document is long because ambiguity is expensive to leave behind, not because length itself was the goal.
10. Build the thing so that someone who has never met you could pick it up, read this document, and know exactly what to do next.

---
                                          
**End of specification.** Every section from 1 through 90 requested is present above, in order. Where a section's honest content is a boundary or a non-goal rather than a feature (e.g., Sections 14, 55, 63), that boundary is stated as a decision, not left as a silent gap — consistent with this document's own first Final Engineering Principle.
