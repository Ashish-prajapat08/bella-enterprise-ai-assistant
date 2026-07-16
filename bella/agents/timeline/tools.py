"""Timeline Agent tool implementations (§48).

Tools:
1. **get_timeline_health** — Analyzes the DAG, critical path, and risks.
2. **get_timeline_recommendation** — Recommends what to do next based on bottlenecks.
3. **add_milestone** — Adds a new item to the timeline, enforcing DAG validity.
"""

from __future__ import annotations

from typing import Any, Optional

from bella.agents.base import (
    ParameterSchema,
    Tool,
    ToolMetadata,
    ToolRequest,
    ToolResult,
    ToolStatus,
)
from bella.agents.timeline.engine import (
    assess_timeline_health,
    generate_timeline_recommendations,
    validate_dependencies,
)
from bella.memory.models import CoupleProfile, TodoItem, TodoStatus
from bella.memory.state import ConversationState


class GetTodoListTool(Tool):
    """Retrieve the user's current to-do list."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="get_todo_list",
            description="Retrieve the user's current to-do list",
            parameters=[],
            reads_state=["todo_state"],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        state = self._extract_state(request.parameters)
        items = state.todo_state if state else []

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={"items": [item.model_dump() for item in items]},
        )

    @staticmethod
    def _extract_state(params: dict) -> Optional[ConversationState]:
        raw = params.get("state")
        if raw is None:
            return None
        if isinstance(raw, ConversationState):
            return raw
        return ConversationState.model_validate(raw)


class GetTimelineHealthTool(Tool):
    """Assess project timeline health, critical paths, and bottlenecks."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="get_timeline_health",
            description="Assess project timeline health, critical paths, and bottlenecks",
            parameters=[],
            reads_state=["todo_state", "couple_profile"],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        state = self._extract_state(request.parameters)
        items = state.todo_state if state else []
        profile = state.couple_profile if state else CoupleProfile()

        health = assess_timeline_health(items, profile)

        health_data = health.model_dump()
        if profile.wedding_date:
            health_data["wedding_date"] = profile.wedding_date

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=health_data,
        )

    @staticmethod
    def _extract_state(params: dict) -> Optional[ConversationState]:
        raw = params.get("state")
        if raw is None:
            return None
        if isinstance(raw, ConversationState):
            return raw
        if isinstance(raw, dict):
            return ConversationState(**raw)
        return None


class GetTimelineRecommendationTool(Tool):
    """Get the next recommended planning action and any new milestones."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="get_timeline_recommendation",
            description="Recommend the most critical next step based on timeline dependencies",
            parameters=[],
            reads_state=["todo_state", "couple_profile"],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        state = GetTimelineHealthTool._extract_state(request.parameters)
        items = state.todo_state if state else []
        profile = state.couple_profile if state else CoupleProfile()

        rec = generate_timeline_recommendations(items, profile)

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=rec.model_dump(),
        )


class AddMilestoneTool(Tool):
    """Add a new milestone/task to the timeline, ensuring no circular dependencies."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="add_milestone",
            description="Add a new task to the timeline, validating dependencies (DAG)",
            parameters=[
                ParameterSchema(
                    name="title",
                    type="str",
                    description="Title of the task",
                ),
                ParameterSchema(
                    name="category",
                    type="str",
                    description="Task category (e.g., 'venue', 'photography')",
                    required=False,
                ),
                ParameterSchema(
                    name="depends_on",
                    type="list[str]",
                    description="List of TodoItem IDs this task depends on",
                    required=False,
                ),
                ParameterSchema(
                    name="session_id",
                    type="str",
                    description="Session ID for the task",
                ),
            ],
            reads_state=["todo_state"],
            writes_state=["todo_state"],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        params = request.parameters
        
        title = params.get("title")
        session_id = params.get("session_id")
        
        if not title or not session_id:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameters: 'title' and 'session_id'",
            )

        depends_on = params.get("depends_on", [])
        
        new_item = TodoItem(
            session_id=session_id,
            title=title,
            category=params.get("category"),
            depends_on=depends_on,
            status=TodoStatus.PENDING,
        )

        state = GetTimelineHealthTool._extract_state(request.parameters)
        current_items = state.todo_state if state else []
        
        # Validate that adding this doesn't break the DAG
        proposed_items = current_items + [new_item]
        val_result = validate_dependencies(proposed_items)
        
        if not val_result.is_valid:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Invalid dependencies",
                data=val_result.model_dump(),
            )
            
        if state is not None:
            state.todo_state.append(new_item)

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={
                "action": "insert",
                "item": new_item.model_dump(mode="json"),
            },
        )


class CompleteTodoTool(Tool):
    """Mark an existing timeline task as completed."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="complete_todo",
            description="Mark a task as completed",
            parameters=[
                ParameterSchema(
                    name="title",
                    type="str",
                    description="Title of the task to complete",
                ),
            ],
            reads_state=["todo_state"],
            writes_state=["todo_state"],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        params = request.parameters
        title = params.get("title")
        
        if not title:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing 'title' parameter",
            )

        state = GetTimelineHealthTool._extract_state(params)
        if not state or not state.todo_state:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="No tasks exist in timeline",
            )

        # Find matching task
        target = next((item for item in state.todo_state if item.title.lower() == title.lower()), None)
        if not target:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message=f"Task '{title}' not found",
            )

        target.status = TodoStatus.COMPLETED

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={
                "action": "complete",
                "item": target.model_dump(mode="json"),
            },
        )
