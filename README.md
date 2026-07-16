# BELLA Enterprise AI System 💍

> **Production-Grade Multi-Agent AI Planning Platform**

BELLA is an enterprise-oriented AI planning system built to demonstrate how modern AI applications can be engineered beyond prompt engineering alone.

The platform combines specialized AI agents, deterministic decision engines, workflow orchestration, persistent memory, hybrid retrieval, enterprise guardrails, and continuous evaluation into a modular architecture designed for real-world planning workflows.

![Python](https://img.shields.io/badge/Python-3.13-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-green)
![OpenAI](https://img.shields.io/badge/OpenAI-GPT--4.1-black)
![Anthropic](https://img.shields.io/badge/Anthropic-Claude-orange)
![Architecture](https://img.shields.io/badge/Architecture-Multi--Agent-red)
![Tests](https://img.shields.io/badge/Tests-Pytest-success)

---

## Overview

Bella is a production-oriented AI planning platform built using enterprise software engineering principles.

Rather than relying on a single LLM prompt, the system decomposes complex planning tasks into specialized agents coordinated through a deterministic workflow engine.

It is an enterprise AI platform designed around modern software engineering principles rather than prompt engineering alone.

Instead of routing every request directly to a Large Language Model, Bella decomposes complex planning tasks into specialized components that collaborate through a deterministic workflow engine.

The current reference implementation demonstrates this architecture using the wedding planning domain, but the platform itself is domain-agnostic and can be adapted for healthcare, finance, legal, real estate, customer operations, and other enterprise planning workflows.

---


## Why BELLA?

Most AI assistants follow a straightforward execution flow:

```text
User
   ↓
 Large Language Model
   ↓
Response
```

This architecture is simple and effective for conversational use cases, but it becomes increasingly difficult to maintain as business logic, memory, governance, and domain-specific workflows grow.

BELLA adopts a different engineering philosophy.

Instead of treating the LLM as the application itself, BELLA treats it as a reasoning component within a larger deterministic system.

Every user request passes through specialized layers responsible for planning, orchestration, business validation, state management, and safety before generating the final response.

```text
User
   ↓
Input Guardrails
   ↓
Workflow Engine
   ↓
Planner Agent
   ↓
Specialized AI Agents
   ↓
Deterministic Decision Engine
   ↓
Persistent Memory
   ↓
Knowledge Retrieval
   ↓
Output Guardrails
   ↓
Response
```

This architecture enables:

- Modular and independently testable components
- Deterministic business logic
- Persistent conversation state
- Explainable decision making
- Safe tool execution
- Enterprise scalability
- Continuous evaluation and improvement

---


## Key Features

### 🤖 Multi-Agent Architecture

Dedicated AI agents collaborate to solve domain-specific planning tasks while maintaining clear ownership boundaries.

### 🧠 Planner-Driven Workflow

Every request is analyzed, planned, and routed before execution instead of relying on direct LLM responses.

### ⚖️ Deterministic Decision Engine

Critical business rules such as budget validation, vendor scoring, and governance are implemented using deterministic Python code.

### 💾 Persistent Conversation Memory

Conversation state is preserved across interactions, enabling contextual and multi-turn planning experiences.

### 📚 Hybrid Retrieval-Augmented Generation (RAG)

Knowledge responses are grounded using hybrid retrieval, document ranking, and citations.

### 🛡️ Enterprise Guardrails

Input and output guardrails validate requests, tool permissions, hallucination risks, jailbreak attempts, and PII.

### 🔌 Multiple Interfaces

BELLA can be used through both an interactive CLI and a FastAPI REST API.

### 🧪 Comprehensive Testing

Includes unit tests, integration tests, workflow validation, API testing, and deterministic business rule verification.


---

# System Architecture

Bella is built as a collection of loosely coupled components where every layer has a single responsibility and can evolve independently.

```
                        +----------------------+
                        |        User          |
                        +----------+-----------+
                                   |
                                   v
                        +----------------------+
                        |     Guardrails       |
                        +----------+-----------+
                                   |
                                   v
                        +----------------------+
                        |   Workflow Engine    |
                        +----------+-----------+
                                   |
                 +-----------------+-----------------+
                 |                                   |
                 v                                   v
      +-------------------+             +----------------------+
      |   Planner Agent   |             |   Decision Engine    |
      +---------+---------+             +----------+-----------+
                |                                   |
                +-----------------+-----------------+
                                  |
                                  v
        +------------------------------------------------------+
        |              Specialized AI Agents                   |
        +------------------------------------------------------+
        |                                                      |
        |  • Budget Agent                                      |
        |  • Vendor Agent                                      |
        |  • Timeline Agent                                    |
        |  • Knowledge Agent                                   |
        |  • Reflection Agent                                  |
        +-------------------------+----------------------------+
                                  |
                                  v
                     +--------------------------+
                     | Persistent Memory Layer  |
                     +------------+-------------+
                                  |
                                  v
                     +--------------------------+
                     | Hybrid Knowledge (RAG)   |
                     +------------+-------------+
                                  |
                                  v
                     +--------------------------+
                     |      LLM Gateway         |
                     +------------+-------------+
                                  |
                                  v
                           Final Response
```

---

# Engineering Philosophy

BELLA was designed with the philosophy that Large Language Models should perform reasoning—not own the entire application.

The platform separates planning, orchestration, business rules, memory, governance, and retrieval into independent components, allowing every layer to evolve, scale, and be tested independently.

The core engineering principles behind BELLA are:

- **Separation of Concerns** – Every module owns a single responsibility.
- **Planner-First Execution** – User requests are planned before execution.
- **Deterministic Business Logic** – Critical decisions remain implemented in Python rather than delegated to the LLM.
- **State Ownership** – Every agent owns and modifies only its designated slice of the conversation state.
- **Dependency Injection** – Components receive dependencies instead of constructing them internally.
- **Strong Typing** – Pydantic models define contracts across every layer.
- **Modular Architecture** – Individual layers can be replaced without affecting the rest of the platform.
- **Enterprise Guardrails** – Every request and response passes deterministic validation.
- **Production-Ready Design** – Maintainability and extensibility are prioritized over rapid prototyping.
- 
---

# Technology Stack

| Layer | Technology |
|-------|------------|
| Language | Python 3.12+ |
| API | FastAPI |
| Validation | Pydantic v2 |
| Dependency Injection | Custom Container |
| LLM Providers | OpenAI / Anthropic |
| Database | SQLite (Replaceable) |
| Architecture | Multi-Agent |
| Retrieval | Hybrid RAG |
| Testing | Pytest |
| Configuration | Pydantic Settings |
| HTTP Client | HTTPX |
| CLI | Python CLI |



---

# Project Statistics

| Metric | Value |
|---------|------:|
| AI Agents | 6 |
| Architecture Layers | 8+ |
| Python Files | 90+ |
| Unit & Integration Tests | 90+ |
| Business Domains | Budget, Vendor, Timeline, Knowledge, Reflection |
| Interfaces | CLI + REST API |
| Memory | Persistent SQLite Conversation Store |
| AI Providers | OpenAI & Anthropic |


---

# Project Structure

```text
bella/
├── agents/              # Specialized AI agents
├── api/                 # FastAPI service layer
├── governance/          # Guardrails & decision engine
├── llm/                 # LLM gateway & providers
├── memory/              # Persistent state & repositories
├── orchestration/       # Planner & workflow engine
├── eval/                # Evaluation harness
├── config.py
├── container.py
└── main.py

tests/
├── unit/
└── integration/
```

The project follows a layered architecture where each module owns a well-defined responsibility, enabling independent development, testing, and maintenance.

# Core Technologies

| Category | Technologies |
|----------|--------------|
| Programming Language | Python 3.13 |
| Backend Framework | FastAPI |
| Validation | Pydantic v2 |
| Database | SQLite |
| AI Providers | OpenAI, Anthropic |
| Retrieval | Hybrid RAG |
| Testing | Pytest |
| HTTP Client | HTTPX |
| Dependency Injection | Custom Container |
| Configuration | Pydantic Settings |

---

# Core Components

| Component | Responsibility |
|------------|----------------|
| Planner Agent | Understands user intent and generates execution plans |
| Workflow Engine | Coordinates execution across specialized agents |
| Production Invoker | Routes workflow requests to the correct tools |
| Parameter Mapper | Converts planner outputs into tool-compatible parameters |
| Decision Engine | Executes deterministic business rules |
| Guardrails | Validates requests and responses |
| Memory Layer | Maintains persistent conversation state |
| Knowledge Layer | Performs hybrid retrieval and grounding |
| Reflection Agent | Evaluates completed conversations for future improvements |

---

# Enterprise Design Decisions

Some of the major architectural decisions made while building BELLA include:

- Planner-first execution instead of direct tool invocation
- Deterministic Python business rules instead of LLM-generated logic
- State ownership through dedicated agent write slices
- Workflow orchestration instead of monolithic prompting
- Modular dependency injection for testability
- Hybrid retrieval for grounded responses
- Guardrails before and after every model interaction

These decisions prioritize reliability, traceability, maintainability, and production readiness over rapid prototyping.


# Request Lifecycle

Every user request follows a deterministic execution pipeline:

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
Intent Classification & Parameter Extraction
   │
   ▼
Production Invoker
   │
   ▼
Specialized Domain Agent
   │
   ▼
Business Logic / Tool Execution
   │
   ▼
Conversation State Update
   │
   ▼
Output Guardrails
   │
   ▼
Formatted Response
```

This execution pipeline ensures every request is planned, validated, executed, and verified before being returned to the user.

---

# Agent Execution Flow

Bella follows a planning-first execution strategy.

Unlike traditional chatbots that immediately query an LLM, Bella first constructs an execution plan before invoking specialized agents.

```text
User

↓

Planner Agent

↓

Execution Plan

↓

Workflow Engine

↓

Specialized Agents

↓

Decision Engine

↓

Memory Update

↓

Response

↓

Reflection
```

Each agent owns a specific business capability.

| Agent | Responsibility |
|-------|----------------|
| Planner Agent | Intent understanding and execution planning |
| Budget Agent | Budget allocation, recommendations, savings analysis |
| Vendor Agent | Vendor search, ranking, confidence scoring |
| Timeline Agent | Dependency graph, milestones, planning risks |
| Knowledge Agent | Hybrid retrieval and contextual grounding |
| Reflection Agent | Prompt analysis and continuous improvement |

---

# Workflow Philosophy

Bella follows a **Plan → Execute → Evaluate → Improve** lifecycle.

```text
Plan

↓

Execute

↓

Validate

↓

Store

↓

Evaluate

↓

Improve
```

This architecture keeps planning, execution, governance, and learning separated into independent modules, making the platform easier to maintain, test, and extend.

---

# Features

## Multi-Agent Architecture

Instead of relying on a single LLM prompt, Bella decomposes complex tasks into specialized AI agents that collaborate through a deterministic workflow engine.

- Planner Agent
- Budget Agent
- Vendor Agent
- Timeline Agent
- Knowledge Agent
- Reflection Agent

---

## Enterprise Memory

Bella maintains persistent conversation state across sessions.

Supported memory includes:

- User Profile
- Budget
- Timeline
- Vendor Preferences
- Conversation History
- Session Checkpoints

---

## Deterministic Decision Engine

Critical business decisions are implemented using deterministic code instead of LLM reasoning.

Examples include:

- Budget validation
- Vendor confidence thresholds
- Prompt promotion gating
- Policy evaluation

---

## Hybrid Retrieval

Knowledge retrieval combines multiple retrieval strategies to maximize relevance.

Capabilities include:

- Hybrid Search
- Document Ranking
- Relevance Grading
- Context Construction

---

## Enterprise Guardrails

Bella validates every interaction before and after model execution.

Guardrails include:

- Prompt Injection Detection
- Jailbreak Detection
- Tool Permission Validation
- Retrieval Sufficiency Checks
- Output Validation
- PII Redaction
- Structured Failure Responses

---

## Continuous Improvement

Bella includes a Reflection Agent and Evaluation Harness that analyze completed conversations and propose prompt improvements through a fully governed approval process.

---

# Installation

## Clone the repository

```bash
git clone https://github.com/<your-username>/bella.git

cd bella
```

## Create virtual environment

```bash
python -m venv .venv
```

Activate it.

### Windows

```bash
.venv\Scripts\activate
```

### macOS / Linux

```bash
source .venv/bin/activate
```

---

## Install dependencies

```bash
pip install -r requirements.txt
```

---

## Configure environment

Create a `.env` file.

```env
OPENAI_API_KEY=your_api_key

ANTHROPIC_API_KEY=your_api_key

BELLA_LLM_PROVIDER=openai
```

---

# Running Bella

## CLI

```bash
python -m bella.main
```

---

## FastAPI

```bash
uvicorn bella.api.main:app --reload
```

Open:

```
http://127.0.0.1:8000/docs
```

to access the interactive Swagger UI.

---

# Testing

BELLA emphasizes deterministic behavior through comprehensive automated testing.

The project includes:

- ✅ Unit Tests
- ✅ Integration Tests
- ✅ API Tests
- ✅ Workflow Validation
- ✅ Business Rule Verification
- ✅ Planner Validation
- ✅ Guardrail Validation
- ✅ Memory Persistence Tests

Run the complete test suite:

```bash
pytest
```

Run only unit tests:

```bash
pytest tests/unit
```

Run integration tests:

```bash
pytest tests/integration
```

---

# Future Roadmap

The current implementation focuses on the assessment scope while keeping the architecture extensible for future enhancements.

Planned improvements include:

- Dockerized deployment
- Redis-backed distributed memory
- Streaming LLM responses
- MCP integration
- Authentication & Authorization
- Observability & Metrics
- Conversation Analytics
- Human-in-the-loop approval workflows
- Production deployment on cloud infrastructure
- CI/CD pipelines

---

# Contributing

Contributions are welcome.

Please open an issue before submitting major changes so architecture decisions can be discussed first.

---

# License

This project is released under the MIT License.

---

# Acknowledgements

Bella was designed as a production-oriented reference implementation for enterprise multi-agent AI systems.

The project emphasizes software engineering, modular architecture, deterministic decision making, workflow orchestration, and continuous evaluation rather than treating an LLM as the entire application.


# System Architecture

```mermaid
flowchart TD

    U[User]

    G1[Input Guardrails]

    WF[Workflow Engine]

    P[Planner Agent]

    PI[Production Invoker]

    BA[Budget Agent]
    VA[Vendor Agent]
    TA[Timeline Agent]
    KA[Knowledge Agent]
    RA[Reflection Agent]

    BL[Deterministic Business Logic]

    MEM[(Conversation State)]

    G2[Output Guardrails]

    R[Response]

    U --> G1
    G1 --> WF
    WF --> P
    P --> PI

    PI --> BA
    PI --> VA
    PI --> TA
    PI --> KA
    PI --> RA

    BA --> BL
    VA --> BL
    TA --> BL
    KA --> BL
    RA --> BL

    BL --> MEM
    MEM --> G2
    G2 --> R
```
| Layer | Responsibility |
|--------|----------------|
| API Layer | Handles REST requests |
| Planner | Understands user intent |
| Workflow Engine | Orchestrates execution |
| Production Invoker | Routes requests to domain tools |
| Agents | Domain-specific reasoning |
| Business Logic | Deterministic execution |
| Memory | Persistent conversation state |
| Guardrails | Safety and validation |



## Request Flow

1. User submits a request.
2. Input guardrails validate the request.
3. Planner extracts intent and parameters.
4. Workflow Engine coordinates execution.
5. Production Invoker selects the appropriate agent.
6. Domain tools execute deterministic business logic.
7. Conversation state is updated.
8. Output guardrails validate the response.
9. Final response is returned.

## 📚 Documentation

- [Architecture](docs/architecture.md)
- [Engineering Decisions](docs/engineering-decisions.md)
- [Testing Strategy](docs/testing.md)
- [Future Roadmap](docs/roadmap.md)


---

Built with ❤️ using Python, FastAPI, OpenAI, Anthropic, and enterprise software engineering principles.