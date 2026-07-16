"""Vendor Agent tool implementations (§47).

Two tools matching the spec's declared tools for the Vendor Agent:

1. **search_vendors** — Filter and rank vendors by constraints.
   Reads couple_profile, budget_state, vendor dataset.
2. **compute_match_score** — Compute a deterministic match score
   for a single vendor. Read-only.

Each tool implements the Tool interface (Module 4) and delegates
scoring and ranking to scoring.py and engine.py.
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
from bella.agents.vendor.engine import search_and_rank_vendors
from bella.agents.vendor.models import ScoringWeights
from bella.agents.vendor.scoring import score_vendor
from bella.memory.models import CoupleProfile, Vendor, VendorCategory
from bella.memory.state import ConversationState


class SearchVendorsTool(Tool):
    """Filter and rank vendors by constraints (§47).

    Takes a vendor dataset + couple profile and returns ranked
    recommendations with full explanations.
    """

    def __init__(
        self,
        vendor_dataset: list[Vendor] | None = None,
        confidence_floor: float = 0.60,
    ) -> None:
        """Initialize with vendor dataset and confidence floor.

        Args:
            vendor_dataset: Static vendor dataset (§14). Injected at
                construction time. In production, loaded from data store.
            confidence_floor: Minimum confidence to return results.
                Maps to BellaConfig.vendor_confidence_floor.
        """
        self._vendors = vendor_dataset or []
        self._confidence_floor = confidence_floor

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="search_vendors",
            description="Filter and rank vendors by budget, location, style, and category",
            parameters=[
                ParameterSchema(
                    name="category",
                    type="str",
                    description="Vendor category to search (e.g., 'photography', 'venue')",
                ),
                ParameterSchema(
                    name="max_results",
                    type="int",
                    description="Maximum number of recommendations (default 5)",
                    required=False,
                    default=5,
                ),
            ],
            reads_state=["couple_profile", "budget_state", "vendor_matches"],
            writes_state=["vendor_matches"],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Search and rank vendors."""
        params = request.parameters

        category = params.get("category")
        max_results = params.get("max_results", 5)

        # Extract state
        state = self._extract_state(params)
        profile = state.couple_profile if state else CoupleProfile()
        budget_categories = state.budget_state if state else []

        if not self._vendors:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.SUCCESS,
                data={
                    "recommendations": [],
                    "total_candidates": 0,
                    "total_returned": 0,
                    "warnings": ["No vendor dataset loaded."],
                },
            )

        result = search_and_rank_vendors(
            vendors=self._vendors,
            profile=profile,
            category=category,
            budget_categories=budget_categories,
            confidence_floor=self._confidence_floor,
            max_results=int(max_results) if max_results else 5,
        )

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=result.model_dump(),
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


class ComputeMatchScoreTool(Tool):
    """Compute a deterministic match score for a single vendor (§47).

    Read-only. Returns the full score breakdown with confidence
    and missing information.
    """

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="compute_match_score",
            description="Compute a deterministic match score for a vendor with full breakdown",
            parameters=[
                ParameterSchema(
                    name="vendor",
                    type="Vendor",
                    description="The vendor to score (as dict or Vendor object)",
                ),
            ],
            reads_state=["couple_profile"],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        """Compute match score for a single vendor."""
        params = request.parameters

        vendor_data = params.get("vendor")
        if vendor_data is None:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'vendor'",
            )

        try:
            vendor = (
                vendor_data
                if isinstance(vendor_data, Vendor)
                else Vendor(**vendor_data)
            )
        except Exception as e:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message=f"Invalid vendor data: {e}",
            )

        # Extract profile from state or params
        state = params.get("state")
        if isinstance(state, ConversationState):
            profile = state.couple_profile
        elif isinstance(state, dict):
            profile = ConversationState(**state).couple_profile
        else:
            profile = CoupleProfile()

        budget = params.get("budget_for_category")

        result = score_vendor(vendor, profile, budget)

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={
                "vendor_name": vendor.name,
                "match_score": result.match_score,
                "breakdown": result.breakdown.model_dump(),
                "confidence": result.confidence,
                "confidence_level": result.confidence_level.value,
                "missing_info": [m.model_dump() for m in result.missing_info],
            },
        )
