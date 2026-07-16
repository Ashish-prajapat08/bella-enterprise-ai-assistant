"""Orchestration layer — Planner Agent and (future) Workflow Engine (§20).

This package contains the orchestration components that sit between the
Interface Layer and the Domain Agent Layer. Per §20:

- **Planner Agent** (§45): Decides *what should happen this turn* —
  intent classification, agent selection, execution plan generation.
- **Workflow Engine** (§51): Decides *how that plan is executed* —
  retries, checkpoints, state-slice enforcement. (Future module.)

Sub-modules:
- models.py   — Planning result models (UserIntent, PlanStep, ExecutionPlan)
- intent.py   — Intent classification interface + implementations
- planner.py  — PlannerAgent implementation
"""
