"""Timeline Agent package — dependency engine and milestone generator (§48).

This package contains the Timeline Agent and its domain tools. The Timeline
Agent is responsible for:

- Generating structured planning milestones.
- Building and validating dependency graphs (BR-4).
- Detecting critical paths and planning bottlenecks.
- Estimating timeline risk and health.
- Making explainable recommendations.

Critical rule (§48): The Timeline Agent is NOT a simple to-do list manager.
It is a dependency engine. It understands that "Photography" depends on
"Venue" because the photographer needs to know where to go.

Sub-modules:
- models.py   — Timeline risk, health, and recommendation models
- engine.py   — Dependency DAG, critical path, risk detection
- tools.py    — Tool implementations
- agent.py    — TimelineAgent implementation
"""
