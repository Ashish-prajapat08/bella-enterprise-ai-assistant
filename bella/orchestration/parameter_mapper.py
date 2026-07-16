"""Parameter Mapper — translates Planner entities to Tool parameters.

The Planner extracts entities using LLM-friendly names (e.g., ``budget_amount``,
``vendor_category``, ``todo_title``). Tools expect their own parameter names
(e.g., ``total_budget``, ``category``, ``title``). This module bridges that gap.

Responsibilities:
- Planner parameter name → Tool parameter name translation
- Injection of ``ConversationState`` into ``params["state"]``
- Injection of ``session_id`` into ``params["session_id"]``
- Agent-specific rename rules

This module does NOT modify Planner, Tools, or Agent interfaces.
"""

from __future__ import annotations

from typing import Any
import re

from bella.memory.state import ConversationState


# ═══════════════════════════════════════════════════════════════════════
# Per-agent rename tables
# ═══════════════════════════════════════════════════════════════════════
#
# Keys: planner entity name  →  Values: tool parameter name
# Only names that differ are listed; identical names pass through.

_BUDGET_RENAMES: dict[str, str] = {
    "category": "category_name",
    "allocated": "allocated_amount",
    "spent": "spent_amount",
}

_VENDOR_RENAMES: dict[str, str] = {
    "vendor_category": "category",
}

_TIMELINE_RENAMES: dict[str, str] = {
    "todo_title": "title",
}

_KNOWLEDGE_RENAMES: dict[str, str] = {}

_AGENT_RENAME_TABLES: dict[str, dict[str, str]] = {
    "budget_agent": _BUDGET_RENAMES,
    "vendor_agent": _VENDOR_RENAMES,
    "timeline_agent": _TIMELINE_RENAMES,
    "knowledge_agent": _KNOWLEDGE_RENAMES,
}


_BUDGET_NUMERIC_KEYS = {
    "budget_amount",
    "allocated_amount",
    "spent_amount",
    "total_budget",
}

def _normalize_currency(value: Any) -> Any:
    """Normalize Indian currency strings into floats."""
    if isinstance(value, (int, float)):
        return float(value)
        
    if not isinstance(value, str):
        return value
        
    original = value
    # Clean string
    cleaned = value.lower().replace(",", "").replace("₹", "").replace(" ", "").replace("$", "")
    
    multiplier = 1.0
    if "lakh" in cleaned:
        multiplier = 100000.0
        cleaned = cleaned.replace("lakh", "").replace("s", "")
    elif "crore" in cleaned:
        multiplier = 10000000.0
        cleaned = cleaned.replace("crore", "").replace("s", "")
    elif "k" in cleaned:
        multiplier = 1000.0
        cleaned = cleaned.replace("k", "")
        
    try:
        return float(cleaned) * multiplier
    except ValueError:
        return original


# ═══════════════════════════════════════════════════════════════════════
# ParameterMapper
# ═══════════════════════════════════════════════════════════════════════


class ParameterMapper:
    """Translates Planner-space parameters into Tool-space parameters.

    A single ``map()`` call produces a ready-to-use ``dict`` that can
    be passed directly into a ``ToolRequest.parameters``.  The mapper
    never mutates its inputs — it always returns a new dict.

    Usage::

        mapper = ParameterMapper()
        tool_params = mapper.map(
            agent_name="budget_agent",
            tool_name="get_budget_summary",
            planner_params=step.parameters,
            state=state,
        )
    """

    def map(
        self,
        agent_name: str,
        tool_name: str,
        planner_params: dict[str, Any],
        state: ConversationState,
    ) -> dict[str, Any]:
        """Translate planner parameters into tool-ready parameters.

        Args:
            agent_name: The dispatched agent (e.g., ``"budget_agent"``).
            tool_name: The selected tool (e.g., ``"get_budget_summary"``).
            planner_params: Raw parameters from ``PlanStep.parameters``.
            state: The current ``ConversationState``.

        Returns:
            A new dict containing renamed parameters plus injected
            ``state`` and ``session_id``.
        """
        # 1. Rename planner keys → tool keys
        rename_table = _AGENT_RENAME_TABLES.get(agent_name, {})
        mapped: dict[str, Any] = {}

        for key, value in planner_params.items():
            if key == "budget_amount" and agent_name == "budget_agent":
                if tool_name == "update_budget_category":
                    tool_key = "allocated_amount"
                elif tool_name == "recommend_allocations":
                    tool_key = "total_budget"
                else:
                    tool_key = rename_table.get(key, key)
            else:
                tool_key = rename_table.get(key, key)
                
            # Avoid overwriting an already-mapped key
            if tool_key not in mapped:
                if tool_key in _BUDGET_NUMERIC_KEYS or key in _BUDGET_NUMERIC_KEYS:
                    mapped[tool_key] = _normalize_currency(value)
                else:
                    mapped[tool_key] = value

        # 2. Inject ConversationState
        mapped["state"] = state

        # 3. Inject session_id (tools read from params, not from request.session_id)
        mapped.setdefault("session_id", state.session_id)

        return mapped
