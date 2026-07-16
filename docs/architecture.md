# BELLA Architecture

This document explains the overall system architecture of BELLA, the responsibilities of each layer, and the engineering decisions behind the platform.

---

# Table of Contents

1. High-Level Architecture
2. System Philosophy
3. Request Lifecycle
4. Architecture Layers
5. Specialized Agents
6. Conversation State
7. Workflow Engine
8. Decision Engine
9. Guardrails
10. Memory Layer
11. Knowledge Retrieval
12. Reflection Pipeline
13. Design Principles
14. Why This Architecture

---

# High-Level Architecture

BELLA is designed as a layered, production-oriented AI system rather than a traditional chatbot.

Instead of directly connecting a user request to an LLM, every request passes through deterministic orchestration, validation, state management, and specialized AI agents before a response is generated.

```text
                User
                  │
                  ▼
        Input Guardrails
                  │
                  ▼
        Workflow Engine
                  │
                  ▼
          Planner Agent
                  │
                  ▼
     Production Invoker
                  │
                  ▼
      Specialized Agents
                  │
                  ▼
     Deterministic Tools
                  │
                  ▼
      Conversation State
                  │
                  ▼
      Output Guardrails
                  │
                  ▼
            Response
```

---

# System Philosophy

BELLA treats the Large Language Model as a reasoning component rather than the application itself.

The architecture separates:

- Planning
- Orchestration
- Business Logic
- State Management
- Retrieval
- Safety
- Evaluation

Each layer has a single responsibility and communicates through structured contracts.

---

# Request Lifecycle

Every request follows the same deterministic execution flow.

## Step 1

User sends a request.

Example:

```
Allocate 5 lakh to Venue
```

---

## Step 2

Input Guardrails validate the request.

Examples:

- Prompt Injection
- Jailbreak
- Unsupported Requests

---

## Step 3

Workflow Engine receives the request.

Responsibilities:

- Build execution context
- Coordinate execution
- Manage conversation state
- Apply checkpoints

---

## Step 4

Planner Agent analyzes the request.

Outputs include:

- Intent
- Parameters
- Confidence
- Required Agents

Example:

```json
{
  "intent": "budget",
  "action": "allocate",
  "category": "venue",
  "amount": "500000"
}
```

---

## Step 5

Production Invoker selects the correct tool.

Example:

```
Budget Agent

↓

UpdateBudgetCategoryTool
```

---

## Step 6

Business Tool executes deterministic logic.

Examples include:

- Budget allocation
- Vendor ranking
- Timeline updates
- Knowledge retrieval

---

## Step 7

Conversation State is updated.

Only authorized agents modify their owned state slice.

---

## Step 8

Output Guardrails validate the response.

Checks include:

- Hallucination detection
- Tool permissions
- PII redaction
- Safety validation

---

## Step 9

Final response is returned.

---

# Architecture Layers

BELLA consists of several independent layers.

## API Layer

Provides REST endpoints through FastAPI.

Responsibilities:

- HTTP requests
- Response serialization
- Dependency injection

---

## CLI Layer

Interactive command-line interface for local execution.

---

## Workflow Layer

Responsible for orchestration.

Coordinates every execution.

---

## Planner Layer

Converts natural language into structured execution plans.

---

## Production Invoker

Routes planner outputs to deterministic tools.

Acts as the bridge between reasoning and execution.

---

## Agent Layer

Contains specialized domain agents.

Current agents include:

- Budget Agent
- Vendor Agent
- Timeline Agent
- Knowledge Agent
- Reflection Agent

---

## Tool Layer

Implements deterministic business logic.

The LLM never directly changes business state.

---

## Memory Layer

Maintains persistent conversation state.

Stores:

- Profile
- Budget
- Vendors
- Timeline
- Preferences

---

## Governance Layer

Contains:

- Decision Engine
- Guardrails

Ensures deterministic execution.

---

## LLM Layer

Provides a unified interface for:

- OpenAI
- Anthropic

Additional providers can be added without changing business logic.

---

# Specialized Agents

Each agent owns a specific business capability.

| Agent | Responsibility |
|--------|----------------|
| Planner | Intent analysis and planning |
| Budget | Budget management |
| Vendor | Vendor recommendations |
| Timeline | Wedding planning timeline |
| Knowledge | Hybrid retrieval |
| Reflection | Prompt evaluation |

---

# Conversation State

BELLA maintains structured conversation state.

The state includes:

- Couple profile
- Budget
- Vendors
- Timeline
- Conversation history
- Citations

Agents are permitted to modify only their assigned state slice.

This prevents accidental cross-domain mutations.

---

# Workflow Engine

The Workflow Engine coordinates every request.

Responsibilities include:

- Execute planner output
- Invoke specialized agents
- Merge responses
- Update memory
- Trigger checkpoints
- Apply governance

It acts as the central orchestrator of the platform.

---

# Decision Engine

Business rules are implemented using deterministic Python code.

Examples include:

- Budget validation
- Vendor confidence thresholds
- Policy enforcement
- Allocation checks

This ensures predictable behaviour independent of the LLM.

---

# Guardrails

Guardrails execute before and after model interactions.

Input checks include:

- Prompt Injection
- Jailbreak Attempts
- Unsupported Topics

Output checks include:

- Hallucination Detection
- PII Redaction
- Safety Validation

---

# Knowledge Retrieval

Knowledge responses are grounded through hybrid retrieval.

Pipeline:

```
Query

↓

Hybrid Retrieval

↓

Ranking

↓

Relevant Documents

↓

LLM Synthesis

↓

Citations
```

This minimizes hallucinations while preserving natural responses.

---

# Reflection Pipeline

Reflection runs after conversations.

Responsibilities:

- Evaluate responses
- Identify prompt improvements
- Suggest prompt updates
- Support evaluation workflows

Reflection is intentionally separated from runtime execution.

---

# Design Principles

BELLA follows several engineering principles.

- Separation of Concerns
- Dependency Injection
- Strong Typing
- Deterministic Business Logic
- Planner-First Execution
- Modular Design
- Layered Architecture
- Enterprise Guardrails
- Production Readiness

---

# Why This Architecture?

Traditional AI applications often follow:

```
User

↓

LLM

↓

Response
```

BELLA instead follows:

```
User

↓

Planner

↓

Workflow

↓

Specialized Agents

↓

Business Logic

↓

Memory

↓

Guardrails

↓

Response
```

This architecture improves:

- Maintainability
- Testability
- Explainability
- Reliability
- Scalability

while keeping the LLM focused on reasoning instead of business execution.