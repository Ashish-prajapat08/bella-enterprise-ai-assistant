"""Deterministic timeline planning engine (§48).

Every calculation is deterministic. Handles dependency DAG validation (BR-4),
critical path detection, risk analysis, and milestone generation.

Design principles:
- Pure functions: data in, data out.
- Acyclic graph validation using topological sort.
- Risks are determined by missing prerequisites and time constraints.
"""

from __future__ import annotations

from collections import defaultdict, deque
from datetime import date

from bella.agents.timeline.models import (
    DependencyValidationResult,
    MilestoneRecommendation,
    RiskLevel,
    TimelineHealth,
    TimelineRecommendation,
    TimelineRisk,
)
from bella.memory.models import CoupleProfile, TodoItem, TodoStatus

# ══════════════════════════════════════════════════════════════════════════
# Default Timeline Templates
# ══════════════════════════════════════════════════════════════════════════

# Standard Indian wedding milestones and dependencies
DEFAULT_MILESTONES = [
    {
        "title": "Finalize Guest List",
        "category": "planning",
        "depends_on_categories": [],
        "days_before": 180,
    },
    {
        "title": "Book Venue",
        "category": "venue",
        "depends_on_categories": ["planning"],
        "days_before": 150,
    },
    {
        "title": "Hire Photographer",
        "category": "photography",
        "depends_on_categories": ["venue"],
        "days_before": 120,
    },
    {
        "title": "Hire Caterer",
        "category": "catering",
        "depends_on_categories": ["venue"],
        "days_before": 120,
    },
    {
        "title": "Book Decorator",
        "category": "decoration",
        "depends_on_categories": ["venue"],
        "days_before": 90,
    },
]


# ══════════════════════════════════════════════════════════════════════════
# Dependency Graph (DAG) Validation (BR-4)
# ══════════════════════════════════════════════════════════════════════════


def validate_dependencies(items: list[TodoItem]) -> DependencyValidationResult:
    """Validate that the dependency graph is acyclic and referentially intact."""
    item_ids = {item.id for item in items}
    missing_deps = set()
    graph = defaultdict(list)
    in_degree = {item.id: 0 for item in items}

    for item in items:
        for dep_id in item.depends_on:
            if dep_id not in item_ids:
                missing_deps.add(dep_id)
            else:
                graph[dep_id].append(item.id)
                in_degree[item.id] += 1

    # Detect cycles using Kahn's algorithm (Topological Sort)
    queue = deque([node for node in in_degree if in_degree[node] == 0])
    visited_count = 0

    while queue:
        node = queue.popleft()
        visited_count += 1
        for neighbor in graph[node]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    has_cycles = visited_count != len(items)
    
    # If there's a cycle, we can find it via DFS (simplified here to just report existence)
    # A full DFS cycle extraction is possible, but for BR-4 a boolean + subset of nodes is enough.
    cycle_path = []
    if has_cycles:
        cycle_path = [node for node in in_degree if in_degree[node] > 0]

    return DependencyValidationResult(
        is_valid=not has_cycles and not missing_deps,
        has_cycles=has_cycles,
        cycle_path=cycle_path,
        missing_dependencies=list(missing_deps),
    )


# ══════════════════════════════════════════════════════════════════════════
# Critical Path & Health Assessment
# ══════════════════════════════════════════════════════════════════════════


def _build_graph(items: list[TodoItem]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """Build forward and backward adjacency lists."""
    forward = defaultdict(list)  # node -> things that depend on it
    backward = defaultdict(list) # node -> things it depends on
    for item in items:
        for dep_id in item.depends_on:
            forward[dep_id].append(item.id)
            backward[item.id].append(dep_id)
    return forward, backward


def detect_critical_path(items: list[TodoItem]) -> list[str]:
    """Identify the longest chain of dependencies (Critical Path).
    
    Returns the IDs of the items on the critical path.
    Assumes the graph is acyclic.
    """
    if not items:
        return []

    forward, backward = _build_graph(items)
    
    # Find all roots (items with no dependencies)
    roots = [item.id for item in items if not item.depends_on]
    
    # Longest path from any node
    memo: dict[str, list[str]] = {}

    def get_longest_path(node: str) -> list[str]:
        if node in memo:
            return memo[node]
        
        longest_child_path = []
        for child in forward[node]:
            child_path = get_longest_path(child)
            if len(child_path) > len(longest_child_path):
                longest_child_path = child_path
                
        path = [node] + longest_child_path
        memo[node] = path
        return path

    longest_path = []
    for root in roots:
        path = get_longest_path(root)
        if len(path) > len(longest_path):
            longest_path = path

    return longest_path


def assess_timeline_health(
    items: list[TodoItem],
    profile: CoupleProfile,
) -> TimelineHealth:
    """Assess overall project health and detect risks."""
    risks: list[TimelineRisk] = []
    
    # Check DAG validity first
    val_result = validate_dependencies(items)
    if val_result.has_cycles:
        risks.append(TimelineRisk(
            risk_type="dependency_cycle",
            level=RiskLevel.CRITICAL,
            description="A circular dependency was detected in your planning tasks.",
            impacted_item_ids=val_result.cycle_path,
            mitigation="Remove the circular dependency so tasks can be completed in order."
        ))
    if val_result.missing_dependencies:
        risks.append(TimelineRisk(
            risk_type="missing_dependency",
            level=RiskLevel.HIGH,
            description="Tasks depend on items that do not exist.",
            impacted_item_ids=[],
            mitigation="Re-evaluate task prerequisites."
        ))

    # Build category lookup
    cat_to_items = defaultdict(list)
    for item in items:
        if item.category:
            cat_to_items[item.category].append(item)

    # Detect bottleneck risks (e.g. Venue not done but downstream tasks pending)
    venue_items = cat_to_items.get("venue", [])
    venue_done = any(v.status == TodoStatus.COMPLETED for v in venue_items)
    if venue_items and not venue_done:
        # Check if things depending on venue are stuck
        forward, _ = _build_graph(items)
        stuck_items = []
        for v in venue_items:
            for child_id in forward[v.id]:
                stuck_items.append(child_id)
        if stuck_items:
            risks.append(TimelineRisk(
                risk_type="planning_bottleneck",
                level=RiskLevel.HIGH,
                description="Venue is not finalized, blocking downstream tasks like photography and catering.",
                impacted_item_ids=stuck_items,
                mitigation="Finalize the venue immediately to unblock vendors."
            ))

    # Missing milestone risks
    if not venue_items and profile.location:
        risks.append(TimelineRisk(
            risk_type="missing_milestone",
            level=RiskLevel.MEDIUM,
            description="You have a location in mind but no venue booking task.",
            impacted_item_ids=[],
            mitigation="Add a task to finalize your venue."
        ))

    completed = sum(1 for item in items if item.status == TodoStatus.COMPLETED)
    critical_path = detect_critical_path(items) if not val_result.has_cycles else []
    
    is_healthy = not any(r.level in (RiskLevel.HIGH, RiskLevel.CRITICAL) for r in risks)

    return TimelineHealth(
        is_healthy=is_healthy,
        total_items=len(items),
        completed_items=completed,
        critical_path_ids=critical_path,
        risks=risks,
    )


# ══════════════════════════════════════════════════════════════════════════
# Recommendations & Milestone Generation
# ══════════════════════════════════════════════════════════════════════════


def generate_timeline_recommendations(
    items: list[TodoItem],
    profile: CoupleProfile,
) -> TimelineRecommendation:
    """Generate intelligent timeline recommendations based on current state.
    
    This acts as a dependency engine, identifying what the couple should
    focus on NEXT based on DAG execution state.
    """
    health = assess_timeline_health(items, profile)
    
    # 1. Address Critical Risks First
    critical_risks = [r for r in health.risks if r.level == RiskLevel.CRITICAL]
    if critical_risks:
        r = critical_risks[0]
        return TimelineRecommendation(
            recommendation="Fix structural timeline issues immediately.",
            reason=r.description,
            risk_level=RiskLevel.CRITICAL,
            confidence=1.0,
            dependencies=[],
            suggested_next_action=r.mitigation,
        )

    # 2. Address High Risks (Bottlenecks)
    high_risks = [r for r in health.risks if r.level == RiskLevel.HIGH]
    if high_risks:
        r = high_risks[0]
        return TimelineRecommendation(
            recommendation="Unblock your timeline.",
            reason=r.description,
            risk_level=RiskLevel.HIGH,
            confidence=0.95,
            dependencies=[],
            suggested_next_action=r.mitigation,
        )

    # 3. Identify next ready tasks (in progress or pending with satisfied deps)
    item_lookup = {item.id: item for item in items}
    
    def is_ready(item: TodoItem) -> bool:
        if item.status in (TodoStatus.COMPLETED, TodoStatus.SKIPPED):
            return False
        # Check dependencies
        for dep_id in item.depends_on:
            if dep_id in item_lookup:
                dep_status = item_lookup[dep_id].status
                if dep_status not in (TodoStatus.COMPLETED, TodoStatus.SKIPPED):
                    return False
        return True

    ready_items = [item for item in items if is_ready(item)]

    if ready_items:
        # Prioritize items on the critical path
        cp_ready = [item for item in ready_items if item.id in health.critical_path_ids]
        target = cp_ready[0] if cp_ready else ready_items[0]
        
        return TimelineRecommendation(
            recommendation=f"Focus on: {target.title}",
            reason="This is the next logical step in your planning sequence.",
            risk_level=RiskLevel.LOW,
            confidence=0.90,
            dependencies=[item_lookup[dep_id].title for dep_id in target.depends_on if dep_id in item_lookup],
            suggested_next_action=f"Work on '{target.title}' and mark it complete when done.",
        )

    # 4. Generate new milestones if timeline is sparse
    existing_categories = {item.category for item in items if item.category}
    new_milestones = []
    
    for m in DEFAULT_MILESTONES:
        if m["category"] not in existing_categories:
            new_milestones.append(MilestoneRecommendation(
                title=m["title"],
                category=m["category"],
                depends_on_categories=m["depends_on_categories"],
                days_before_wedding=m["days_before"],
                reason=f"Standard milestone for {m['category']} planning.",
            ))

    if new_milestones:
        return TimelineRecommendation(
            recommendation="Expand your timeline.",
            reason="Your timeline is missing key standard milestones.",
            risk_level=RiskLevel.MEDIUM,
            confidence=0.85,
            dependencies=[],
            suggested_next_action="Review and add the suggested milestones to your plan.",
            new_milestones=new_milestones,
        )

    # 5. All done
    return TimelineRecommendation(
        recommendation="You are fully on track!",
        reason="All current milestones are completed and no missing steps detected.",
        risk_level=RiskLevel.LOW,
        confidence=0.95,
        dependencies=[],
        suggested_next_action="Relax and look forward to the big day!",
    )
