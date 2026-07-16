"""Response Formatter — converts ToolResults into natural language.

Extracts structured data from ToolResults and formats them into
concise, human-readable text for the user. Used by the ProductionAgentInvoker.
"""

from typing import Any

from bella.agents.base import ToolResult, ToolStatus


def format_tool_result(tool_name: str, result: ToolResult) -> str:
    """Convert a ToolResult into concise natural language."""
    if result.status == ToolStatus.SUCCESS:
        formatter = _FORMATTERS.get(
            tool_name, lambda d: _format_generic(tool_name, d)
        )
        return formatter(result.data)

    if result.status == ToolStatus.VALIDATION_ERROR:
        return f"Validation error in {tool_name}: {result.error_message}"

    return f"Error in {tool_name}: {result.error_message}"


def _format_budget_summary(data: dict[str, Any]) -> str:
    """Format a budget summary into readable text."""
    total = data.get("total_budget", 0)
    allocated = data.get("total_allocated", 0)
    remaining = data.get("total_remaining", data.get("remaining", total - allocated))
    health = data.get("health", "unknown")
    categories = data.get("categories", [])

    # If a total budget exists but no categories have been allocated yet,
    # show an honest "not yet allocated" message instead of a misleading ₹0 allocated line.
    # This happens when recommend_allocations was called (read-only suggestions)
    # but the user has not yet confirmed any category allocation via update_budget_category.
    if total and total > 0 and allocated == 0 and not categories:
        return (
            f"Budget Overview:\n"
            f"  Total Budget: ₹{total:,.0f}\n"
            f"  Allocated: None yet — no categories have been confirmed.\n\n"
            f"  To allocate your budget, say something like:\n"
            f"  \"Allocate ₹2,50,000 to photography\" or \"Set venue budget to 5 lakh\"."
        )

    lines = [f"Budget Summary (Health: {health.upper() if isinstance(health, str) else health})"]
    lines.append(f"  Total Budget: ₹{total:,.0f}")
    lines.append(f"  Allocated: ₹{allocated:,.0f}")
    lines.append(f"  Remaining: ₹{remaining:,.0f}")

    overallocation = data.get("overallocation_amount", 0)
    if overallocation > 0:
        lines.append(f"  ⚠ OVERALLOCATED: ₹{overallocation:,.0f} over budget!")

    if categories:
        lines.append("  Categories:")
        for cat in categories:
            name = cat.get("category_name", cat.get("name", "Unknown"))
            amt = cat.get("allocated_amount", cat.get("allocated", 0))
            is_over = " (⚠ Overspent)" if cat.get("is_overspent") else ""
            lines.append(f"    • {name}: ₹{amt:,.0f}{is_over}")

    return "\n".join(lines)


def _format_budget_update(data: dict[str, Any]) -> str:
    """Format a budget category update into readable text."""
    action = data.get("action", "updated")
    
    if action == "transfer":
        from_cat = data.get("from_category", {}).get("category_name", "Unknown").title()
        to_cat = data.get("to_category", {}).get("category_name", "Unknown").title()
        amount = data.get("transfer_amount", 0)
        return f"Transferred ₹{amount:,.0f} from {from_cat} to {to_cat}."
        
    cat = data.get("category", {})
    name = cat.get("category_name", "unknown")
    amount = cat.get("allocated_amount", 0)
    return f"Budget {action}: {name} set to ₹{amount:,.0f}."


def _format_vendor_search(data: dict[str, Any]) -> str:
    """Format vendor search results into readable text."""
    recs = data.get("recommendations", [])
    total = data.get("total_returned", len(recs))
    warnings = data.get("warnings", [])

    if not recs:
        msg = "No matching vendors found."
        if warnings:
            msg += " " + " ".join(warnings)
        return msg

    lines = [f"Found {total} vendor recommendation(s):"]
    for i, rec in enumerate(recs, 1):
        vendor = rec.get("vendor", {})
        name = vendor.get("name") if isinstance(vendor, dict) else vendor
        if not name:
            name = rec.get("vendor_name", rec.get("name", "Unknown"))
            
        score = rec.get("match_score", rec.get("score", 0))
        reason = rec.get("reason", "No reason provided")
        trade_offs = rec.get("trade_offs", [])
        diff = rec.get("differentiator")
        missing_info = rec.get("missing_info", [])
        
        lines.append(f"{i}. {name} (Match Score: {score:.0%})")
        lines.append(f"   Reason: {reason}")
        if trade_offs:
            lines.append(f"   Trade-offs: {', '.join(trade_offs)}")
        if diff:
            lines.append(f"   Differentiator: {diff}")
        if missing_info:
            missing_impacts = [m.get("impact", m.get("field_name", "Unknown")) if isinstance(m, dict) else str(m) for m in missing_info]
            if missing_impacts:
                lines.append(f"   Missing Information: {', '.join(missing_impacts)}")

    return "\n".join(lines)


def _format_vendor_score(data: dict[str, Any]) -> str:
    """Format a single vendor score into readable text."""
    name = data.get("vendor_name", "Unknown")
    score = data.get("match_score", 0)
    confidence = data.get("confidence", 0)
    return f"Vendor: {name} — Match Score: {score:.0%}, Confidence: {confidence:.0%}"


def _format_timeline_health(data: dict[str, Any]) -> str:
    """Format timeline health into readable text."""
    wedding_date = data.get("wedding_date")
    total = data.get("total_items", 0)
    
    if wedding_date and total == 0:
        return (
            f"Timeline Status: Initialized\n"
            f"Wedding Date: {wedding_date}\n\n"
            f"No milestones have been created yet.\n"
            f"Suggested Next Step: Type 'Add standard milestones' to generate a baseline plan."
        )

    is_healthy = data.get("is_healthy", False)
    status_str = "Healthy" if is_healthy else "Needs Attention"
    
    completed = data.get("completed_items", 0)

    lines = [f"Timeline Health: {status_str}"]
    lines.append(f"  Tasks: {completed}/{total} completed")
    
    critical_path = data.get("critical_path_ids", [])
    if critical_path:
        lines.append(f"  Critical Path Items: {len(critical_path)}")
        
    risks = data.get("risks", [])
    if risks:
        lines.append(f"  ⚠ {len(risks)} Risk(s) Detected:")
        for r in risks:
            desc = r.get("description", "Unknown risk") if isinstance(r, dict) else getattr(r, "description", "Unknown risk")
            level = str(r.get("level", "UNKNOWN")).upper() if isinstance(r, dict) else str(getattr(r, "level", "UNKNOWN")).upper()
            lines.append(f"    - [{level}] {desc}")
            
    return "\n".join(lines)


def _format_generic(tool_name: str, data: dict[str, Any]) -> str:
    """Fallback formatter for tools without a specific formatter."""
    if not data:
        return f"{tool_name} completed successfully."

    lines = [f"{tool_name} result:"]
    for key, value in data.items():
        if isinstance(value, list):
            lines.append(f"  {key}: {len(value)} item(s)")
        elif isinstance(value, dict):
            lines.append(f"  {key}: (details available)")
        else:
            lines.append(f"  {key}: {value}")
    return "\n".join(lines)


def _format_todo_list(data: dict[str, Any]) -> str:
    """Format the user's to-do list."""
    items = data.get("items", [])
    if not items:
        return "Your to-do list is empty."
        
    lines = ["Your To-Do List:"]
    for i, item in enumerate(items, 1):
        status_mark = "✓" if item.get("status") == "completed" else "☐"
        title = item.get("title", "Unknown Task")
        lines.append(f"{i}. {status_mark} {title}")
    return "\n".join(lines)


def _format_recommend_allocations(data: dict[str, Any]) -> str:
    """Format budget allocation recommendations."""
    total_budget = data.get("total_budget", 0)
    summary = data.get("summary", "Budget Recommendations")
    warnings = data.get("warnings", [])
    allocations = data.get("allocations", [])

    lines = [f"{summary}"]
    if total_budget > 0:
        lines[0] += f" (Total Budget: ₹{total_budget:,.0f})"
    
    if warnings:
        for warning in warnings:
            lines.append(f"⚠ {warning}")
            
    if not allocations:
        lines.append("No allocations recommended.")
        return "\n".join(lines)
        
    lines.append("\nRecommended Allocations:")
    for i, alloc in enumerate(allocations, 1):
        name = alloc.get("category_name", "Unknown")
        amount = alloc.get("recommended_amount", 0)
        pct = alloc.get("recommended_percentage", 0)
        reason = alloc.get("reason", "No reason provided")
        
        lines.append(f"{i}. {name}: ₹{amount:,.0f} ({pct:.0f}%)")
        lines.append(f"   Reason: {reason}")
        
        trade_offs = alloc.get("trade_offs", [])
        if trade_offs:
            lines.append(f"   Trade-offs: {', '.join(trade_offs)}")
            
    return "\n".join(lines)


def _format_overallocation(data: dict[str, Any]) -> str:
    """Format overallocation results."""
    is_over = data.get("is_overallocated", False)
    allocated = data.get("total_allocated", 0)
    budget = data.get("total_budget", 0)
    
    if not is_over:
        return f"Budget Health: ✓ Within budget. (Allocated: ₹{allocated:,.0f} / ₹{budget:,.0f})"
        
    over_amount = data.get("overallocation_amount", 0)
    over_cats = data.get("overallocated_categories", [])
    rec = data.get("recommendation", "")
    
    lines = [f"⚠ OVER BUDGET: You are ₹{over_amount:,.0f} over your total budget!"]
    lines.append(f"  Total Allocated: ₹{allocated:,.0f} / ₹{budget:,.0f}")
    if over_cats:
        lines.append(f"  Overallocated Categories: {', '.join(over_cats)}")
    if rec:
        lines.append(f"  Recommendation: {rec}")
    return "\n".join(lines)


def _format_timeline_recommendation(data: dict[str, Any]) -> str:
    """Format timeline recommendations."""
    recommendation = data.get("recommendation", "No recommendation")
    reason = data.get("reason", "")
    risk = data.get("risk_level", "unknown").upper()
    dependencies = data.get("dependencies", [])
    next_action = data.get("suggested_next_action", "")
    
    lines = [f"Timeline Recommendation: {recommendation}"]
    lines.append(f"  Reason: {reason}")
    lines.append(f"  Risk Level: {risk}")
    if dependencies:
        lines.append(f"  Dependencies: {', '.join(dependencies)}")
    if next_action:
        lines.append(f"  Suggested Next Action: {next_action}")
    
    milestones = data.get("new_milestones", [])
    if milestones:
        lines.append("  Recommended Milestones:")
        for i, m in enumerate(milestones, 1):
            title = m.get("title", "Unknown") if isinstance(m, dict) else getattr(m, "title", "Unknown")
            lines.append(f"    {i}. {title}")
            
    return "\n".join(lines)


# Tool name → formatter
_FORMATTERS: dict[str, Any] = {
    "get_budget_summary": _format_budget_summary,
    "update_budget_category": _format_budget_update,
    "check_overallocation": _format_overallocation,
    "recommend_allocations": _format_recommend_allocations,
    "find_savings": lambda d: _format_generic("find_savings", d),
    "search_vendors": _format_vendor_search,
    "compute_match_score": _format_vendor_score,
    "get_timeline_health": _format_timeline_health,
    "get_timeline_recommendation": _format_timeline_recommendation,
    "add_milestone": lambda d: f"Milestone added: {d.get('title', d.get('item', {}).get('title', 'New milestone'))}.",
    "complete_todo": lambda d: f"Task completed: {d.get('title', d.get('item', {}).get('title', 'Task'))}.",
    "retrieve_hybrid": lambda d: _format_generic("Knowledge retrieval", d),
    "rerank_candidates": lambda d: _format_generic("Document reranking", d),
    "grade_context_relevance": lambda d: _format_generic("Context grading", d),
    "graph_lookup": lambda d: _format_generic("Graph lookup", d),
    "get_todo_list": _format_todo_list,
    "synthesize_knowledge": lambda d: d.get("synthesized_answer", "No answer generated."),
}
