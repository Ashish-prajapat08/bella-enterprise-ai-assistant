"""Budget Agent tool implementations (§46).

Three tools, matching the spec's declared tools for the Budget Agent:

1. **get_budget_summary** — Retrieve the current budget summary with
   health assessment. Read-only.
2. **update_budget_category** — Create or update a budget category
   allocation. Writes to budget_state.
3. **check_overallocation** — Check if total allocations exceed the
   budget ceiling (BR-1). Read-only.

Each tool implements the Tool interface (Module 4) and delegates all
arithmetic to engine.py. No business logic lives in the tool layer —
tools are thin wrappers that translate ToolRequest → engine call → ToolResult.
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
from bella.agents.budget.engine import (
    check_overallocation as engine_check_overallocation,
    compute_budget_summary,
    find_savings_opportunities,
    recommend_allocations,
)
from bella.memory.models import BudgetCategory
from bella.memory.state import ConversationState


class GetBudgetSummaryTool(Tool):
    """Retrieve the current budget summary (§46).

    Reads budget_state and couple_profile.total_budget from the
    ConversationState. Produces a structured BudgetSummary.

    This tool requires the ConversationState to be injected via
    the ``state`` parameter at execution time.
    """

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="get_budget_summary",
            description="Retrieve the current budget summary with health assessment",
            parameters=[],
            reads_state=["budget_state", "couple_profile"],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Compute and return the budget summary.

        Expects ``state`` in request.parameters as a serialized
        ConversationState or as the live object (when called from
        the Workflow Engine).
        """
        state = self._extract_state(request)
        if state is None:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'state' (ConversationState)",
            )

        summary = compute_budget_summary(
            categories=state.budget_state,
            total_budget=state.couple_profile.total_budget,
        )

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=summary.model_dump(),
        )

    @staticmethod
    def _extract_state(request: ToolRequest) -> Optional[ConversationState]:
        """Extract ConversationState from request parameters."""
        raw = request.parameters.get("state")
        if raw is None:
            return None
        if isinstance(raw, ConversationState):
            return raw
        if isinstance(raw, dict):
            return ConversationState(**raw)
        return None


class UpdateBudgetCategoryTool(Tool):
    """Create or update a budget category allocation (§46).

    Writes to budget_state. If the category already exists (matched
    by category_name, case-insensitive), updates its allocation.
    Otherwise, creates a new category.

    This tool returns the updated category and a fresh budget summary
    in its result data.
    """

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="update_budget_category",
            description="Create or update a budget category allocation",
            parameters=[
                ParameterSchema(
                    name="category_name",
                    type="str",
                    description="Name of the budget category (e.g., 'photography')",
                ),
                ParameterSchema(
                    name="allocated_amount",
                    type="float",
                    description="Dollar amount to allocate to this category",
                ),
                ParameterSchema(
                    name="session_id",
                    type="str",
                    description="Session ID for the budget category",
                ),
                ParameterSchema(
                    name="spent_amount",
                    type="float",
                    description="Dollar amount already spent (optional, default 0)",
                    required=False,
                    default=0.0,
                ),
            ],
            reads_state=["budget_state"],
            writes_state=["budget_state"],
        )

    def _handle_transfer(self, request: ToolRequest, params: dict, session_id: str) -> ToolResult:
        category_from = params.get("category_from")
        category_to = params.get("category_to")
        
        # The ParameterMapper maps 'budget_amount' to 'allocated_amount' for this tool
        budget_amount = params.get("budget_amount")
        if budget_amount is None:
            budget_amount = params.get("allocated_amount")

        try:
            transfer_amount = float(budget_amount)
        except (TypeError, ValueError):
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="'budget_amount' must be a number for transfer",
            )
            
        state = self._extract_state(request)
        if state is None:
            return ToolResult(tool_name=self.name, status=ToolStatus.VALIDATION_ERROR, error_message="Missing required parameter: 'state'")

        from_cat = None
        to_cat = None
        for c in state.budget_state:
            if c.category_name.lower() == category_from.strip().lower():
                from_cat = c
            if c.category_name.lower() == category_to.strip().lower():
                to_cat = c
                
        if not from_cat:
            return ToolResult(tool_name=self.name, status=ToolStatus.VALIDATION_ERROR, error_message=f"Category '{category_from}' not found for transfer")

        if transfer_amount < 0 or transfer_amount > from_cat.allocated_amount:
            return ToolResult(tool_name=self.name, status=ToolStatus.VALIDATION_ERROR, error_message=f"Invalid transfer amount: {transfer_amount}")

        from_cat.allocated_amount -= transfer_amount
        if to_cat:
            to_cat.allocated_amount += transfer_amount
        else:
            to_cat = BudgetCategory(
                session_id=session_id,
                category_name=category_to.strip(),
                allocated_amount=transfer_amount,
                spent_amount=0.0,
            )
            state.budget_state.append(to_cat)

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={
                "action": "transfer",
                "transfer_amount": transfer_amount,
                "from_category": from_cat.model_dump(),
                "to_category": to_cat.model_dump(),
            },
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Create or update a budget category."""
        params = request.parameters
        session_id = params.get("session_id")

        # Bypass category_name validation for transfer requests
        if params.get("action") == "reallocate" and params.get("category_from") and params.get("category_to"):
            return self._handle_transfer(request, params, session_id)

        # Standard upsert logic
        category_name = params.get("category_name")
        allocated_amount = params.get("allocated_amount")
        spent_amount = params.get("spent_amount", 0.0)

        # Validate required params
        if not category_name or not isinstance(category_name, str):
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="'category_name' must be a non-empty string",
            )

        try:
            allocated_amount = float(allocated_amount)
        except (TypeError, ValueError):
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="'allocated_amount' must be a number",
            )

        if allocated_amount < 0:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="'allocated_amount' must be >= 0",
            )

        if not session_id or not isinstance(session_id, str):
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="'session_id' must be a non-empty string",
            )

        try:
            spent_amount = float(spent_amount)
        except (TypeError, ValueError):
            spent_amount = 0.0

        state = self._extract_state(request)
        existing_id = None
        
        if state is not None:
            for c in state.budget_state:
                if c.category_name.lower() == category_name.strip().lower():
                    existing_id = c.id
                    break

        # Build the updated category, preserving ID if it exists
        category_kwargs = {
            "session_id": session_id,
            "category_name": category_name.strip(),
            "allocated_amount": allocated_amount,
            "spent_amount": max(spent_amount, 0.0),
        }
        if existing_id is not None:
            category_kwargs["id"] = existing_id
            
        category = BudgetCategory(**category_kwargs)

        if state is not None:
            # Update if exists, else append
            for i, c in enumerate(state.budget_state):
                if c.category_name.lower() == category.category_name.lower():
                    state.budget_state[i] = category
                    break
            else:
                state.budget_state.append(category)

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={
                "action": "upsert",
                "category": category.model_dump(),
            },
        )

    @staticmethod
    def _extract_state(request: ToolRequest) -> Optional[ConversationState]:
        """Extract ConversationState from request parameters."""
        raw = request.parameters.get("state")
        if raw is None:
            return None
        if isinstance(raw, ConversationState):
            return raw
        if isinstance(raw, dict):
            return ConversationState(**raw)
        return None


class CheckOverallocationTool(Tool):
    """Check if total allocations exceed the budget ceiling (BR-1, §46).

    Read-only tool. Compares total_allocated against
    couple_profile.total_budget and returns structured result.
    """

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="check_overallocation",
            description="Check if budget allocations exceed the total budget ceiling (BR-1)",
            parameters=[],
            reads_state=["budget_state", "couple_profile"],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Run the overallocation check."""
        state = self._extract_state(request)
        if state is None:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'state' (ConversationState)",
            )

        result = engine_check_overallocation(
            categories=state.budget_state,
            total_budget=state.couple_profile.total_budget,
        )

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=result.model_dump(),
        )

    @staticmethod
    def _extract_state(request: ToolRequest) -> Optional[ConversationState]:
        """Extract ConversationState from request parameters."""
        raw = request.parameters.get("state")
        if raw is None:
            return None
        if isinstance(raw, ConversationState):
            return raw
        if isinstance(raw, dict):
            return ConversationState(**raw)
        return None


class RecommendAllocationsTool(Tool):
    """Generate balanced allocation recommendations (§46).

    Produces per-category recommendations with reason, confidence,
    and trade-offs. Uses configuration-driven percentage guidelines.
    """

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="recommend_allocations",
            description="Generate balanced budget allocation recommendations",
            parameters=[
                ParameterSchema(
                    name="total_budget",
                    type="float",
                    description="Overall budget ceiling",
                ),
                ParameterSchema(
                    name="categories",
                    type="list[str]",
                    description="Specific categories to recommend for (optional)",
                    required=False,
                ),
            ],
            reads_state=["budget_state", "couple_profile"],
            writes_state=["couple_profile"],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Generate allocation recommendations."""
        params = request.parameters

        total_budget = params.get("total_budget")
        try:
            total_budget = float(total_budget)
        except (TypeError, ValueError):
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="'total_budget' must be a positive number",
            )

        if total_budget <= 0:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="'total_budget' must be > 0",
            )

        state = self._extract_state(request)
        if state is not None:
            state.couple_profile.total_budget = total_budget

        requested_categories = params.get("categories")
        existing = params.get("existing_categories")

        # Parse existing categories if provided
        existing_cats: list[BudgetCategory] | None = None
        if existing and isinstance(existing, list):
            existing_cats = [
                BudgetCategory(**c) if isinstance(c, dict) else c
                for c in existing
            ]

        recommendation = recommend_allocations(
            total_budget=total_budget,
            existing_categories=existing_cats,
            requested_categories=requested_categories,
        )

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=recommendation.model_dump(),
        )

    @staticmethod
    def _extract_state(request: ToolRequest) -> Optional[ConversationState]:
        """Extract ConversationState from request parameters."""
        raw = request.parameters.get("state")
        if raw is None:
            return None
        if isinstance(raw, ConversationState):
            return raw
        if isinstance(raw, dict):
            return ConversationState(**raw)
        return None


class FindSavingsTool(Tool):
    """Identify cost-saving opportunities (§46).

    Analyzes current allocations against industry guidelines and
    identifies categories where spending could be optimized.
    """

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="find_savings",
            description="Identify budget optimization and cost-saving opportunities",
            parameters=[],
            reads_state=["budget_state", "couple_profile"],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Find savings opportunities."""
        state = self._extract_state(request)
        if state is None:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'state' (ConversationState)",
            )

        opportunities = find_savings_opportunities(
            categories=state.budget_state,
            total_budget=state.couple_profile.total_budget,
        )

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={
                "opportunities": [opp.model_dump() for opp in opportunities],
                "count": len(opportunities),
            },
        )

    @staticmethod
    def _extract_state(request: ToolRequest) -> Optional[ConversationState]:
        """Extract ConversationState from request parameters."""
        raw = request.parameters.get("state")
        if raw is None:
            return None
        if isinstance(raw, ConversationState):
            return raw
        if isinstance(raw, dict):
            return ConversationState(**raw)
        return None
