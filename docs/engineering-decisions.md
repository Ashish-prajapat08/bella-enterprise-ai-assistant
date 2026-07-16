# Engineering Decisions

This document explains the key architectural decisions made while building BELLA and the reasoning behind each choice.

The objective of BELLA was not simply to build an AI chatbot, but to design a production-oriented AI system that follows enterprise software engineering principles.

---

# Table of Contents

1. Planner-First Architecture
2. Multi-Agent Design
3. Deterministic Business Logic
4. Workflow Engine
5. Production Invoker
6. State Ownership
7. Persistent Memory
8. Guardrails
9. Hybrid Retrieval
10. Dependency Injection
11. Why Not a Monolithic LLM?
12. Trade-offs

---

# Planner-First Architecture

## Decision

Introduce a Planner Agent before executing any business logic.

## Why?

Instead of allowing every request to directly invoke tools, the Planner first determines:

- User intent
- Required parameters
- Appropriate agent
- Execution plan

This separates reasoning from execution.

---

# Multi-Agent Design

## Decision

Split responsibilities across specialized agents.

Current agents:

- Budget
- Vendor
- Timeline
- Knowledge
- Reflection

## Why?

Each agent owns a single business capability.

Benefits include:

- Better maintainability
- Independent testing
- Clear ownership
- Easier future expansion

---

# Deterministic Business Logic

## Decision

Critical business rules are implemented in Python rather than delegated to the LLM.

Examples include:

- Budget allocation
- Vendor scoring
- Validation rules
- Policy enforcement

## Why?

LLMs are probabilistic.

Business rules should remain deterministic and predictable.

---

# Workflow Engine

## Decision

Centralize orchestration inside a Workflow Engine.

## Responsibilities

- Execute plans
- Dispatch agents
- Coordinate execution
- Update state
- Aggregate responses

## Why?

Without orchestration, execution logic becomes duplicated across agents.

---

# Production Invoker

## Decision

Introduce a dedicated Production Invoker between planning and execution.

## Why?

The planner produces structured plans.

The invoker translates those plans into concrete tool invocations.

This avoids coupling planner outputs directly to tool implementations.

---

# State Ownership

## Decision

Each agent owns a dedicated slice of conversation state.

Examples:

Budget Agent

- Budget allocations

Vendor Agent

- Vendor matches

Timeline Agent

- Timeline tasks

Knowledge Agent

- Citations

## Why?

Restricting state ownership prevents accidental cross-domain mutations and simplifies debugging.

---

# Persistent Memory

## Decision

Conversation state is persisted across interactions.

Stored information includes:

- Couple profile
- Budget
- Timeline
- Vendors
- Preferences

## Why?

Planning applications require continuity across multiple interactions.

---

# Guardrails

## Decision

Apply deterministic validation before and after every model interaction.

Input validation:

- Prompt injection
- Jailbreak attempts
- Unsupported requests

Output validation:

- Hallucination checks
- PII redaction
- Safety validation

## Why?

Enterprise AI systems require predictable and safe behavior.

---

# Hybrid Retrieval

## Decision

Ground knowledge responses using hybrid retrieval.

Pipeline:

Query

↓

Retrieve

↓

Rank

↓

Generate

↓

Citations

## Why?

Grounding responses reduces hallucinations and improves factual accuracy.

---

# Dependency Injection

## Decision

Construct dependencies through a shared container.

## Why?

Dependency Injection provides:

- Loose coupling
- Easier testing
- Better modularity
- Replaceable implementations

---

# Why Not a Monolithic LLM?

Many AI applications follow this pattern:

```text
User
   │
   ▼
LLM
   │
   ▼
Response
```

BELLA instead follows:

```text
User
   │
   ▼
Planner
   │
   ▼
Workflow
   │
   ▼
Specialized Agents
   │
   ▼
Deterministic Logic
   │
   ▼
Memory
   │
   ▼
Guardrails
   │
   ▼
Response
```

This approach separates reasoning from execution and enables production-oriented engineering practices.

---

# Trade-offs

Every architectural decision introduces trade-offs.

Advantages:

- Modular architecture
- Better maintainability
- Easier testing
- Strong separation of concerns
- Predictable business logic
- Enterprise scalability

Disadvantages:

- More components
- Higher implementation complexity
- Additional orchestration overhead
- Increased learning curve

These trade-offs were considered acceptable in exchange for improved maintainability and long-term extensibility.

---

# Conclusion

BELLA demonstrates an architecture where the Large Language Model acts as a reasoning component within a larger deterministic software system.

Planning, orchestration, execution, governance, retrieval, and memory remain independent layers that can evolve without tightly coupling business logic to the underlying model.