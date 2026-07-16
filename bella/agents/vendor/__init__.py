"""Vendor Agent package — vendor discovery, scoring, and recommendation (§47).

This package contains the Vendor Agent and its domain tools. The Vendor
Agent is responsible for:

- Matching vendors to couple preferences (budget, location, style)
- Scoring vendors using deterministic, decomposable logic (BR-5)
- Ranking and recommending vendors with full explanations
- Abstaining when confidence is below the floor (§47, §52)

Critical rules:
- Every score is deterministic and reproducible (EG-5)
- Every recommendation includes: vendor, match_score, confidence,
  reason, trade-offs, and missing_information (BR-5)
- The LLM never computes scores — only phrases results (BR-7)
- Scores below vendor_confidence_floor are not shown to the user

Sub-modules:
- models.py   — Vendor recommendation and scoring value objects
- scoring.py  — Deterministic scoring engine (budget/location/style/rating fit)
- engine.py   — Ranking, filtering, and recommendation engine
- tools.py    — Tool implementations (search_vendors, compute_match_score)
- agent.py    — VendorAgent implementation
"""
