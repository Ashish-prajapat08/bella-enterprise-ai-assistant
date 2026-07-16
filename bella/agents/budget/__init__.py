"""Budget Agent package — budget planning, allocation, and optimization (§46).

This package contains the Budget Agent and its domain tools. The Budget
Agent is responsible for:

- Maintaining the budget ledger (BudgetCategory records)
- Producing accurate summaries of allocated vs. spent vs. remaining
- Detecting overallocation (BR-1)
- Recommending balanced allocations
- Explaining every recommendation with reasons and trade-offs

Critical rule (§46): Every number shown to the user is computed by
deterministic code. The LLM's only role is phrasing results in natural,
empathetic language (BR-7, EG-5).

Sub-modules:
- models.py   — Budget analysis and recommendation value objects
- engine.py   — Deterministic budget calculation engine
- tools.py    — Tool implementations (get_budget_summary, update_budget_category, check_overallocation)
- agent.py    — BudgetAgent implementation
"""
