"""Planning result models — typed value objects for the Planner Agent (§45).

These models define the structured output of the Planner's decision-making:

- **UserIntent**: What the user is asking for (budget, vendor, timeline, etc.)
- **ConversationStage**: Where the couple is in their planning journey.
- **IntentClassification**: The full result of intent analysis.
- **PlanStep**: A single step in the execution plan.
- **ExecutionPlan**: The ordered set of steps for the Workflow Engine.
- **PlannerResult**: The Planner's complete output for a turn.

No business logic lives here — these are pure data containers.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ══════════════════════════════════════════════════════════════════════════
# Intent Classification
# ══════════════════════════════════════════════════════════════════════════


class UserIntent(str, Enum):
    """Classified intent categories the Planner recognizes (§45).

    Each intent maps to exactly one domain agent (or to a Planner-only
    action like greeting/clarification). Multi-intent turns produce
    multiple values, one per dispatched agent.
    """

    BUDGET = "budget"
    VENDOR = "vendor"
    TIMELINE = "timeline"
    KNOWLEDGE = "knowledge"
    GREETING = "greeting"
    PROFILE_UPDATE = "profile_update"
    CLARIFICATION_NEEDED = "clarification_needed"
    OUT_OF_SCOPE = "out_of_scope"


# Maps each domain intent to the agent that handles it
INTENT_TO_AGENT: dict[UserIntent, str] = {
    UserIntent.BUDGET: "budget_agent",
    UserIntent.VENDOR: "vendor_agent",
    UserIntent.TIMELINE: "timeline_agent",
    UserIntent.KNOWLEDGE: "knowledge_agent",
}


class ConversationStage(str, Enum):
    """Where the couple is in their planning journey.

    Used by the Planner to adjust guidance and by the Knowledge Agent
    to filter stage-appropriate content (US-4).
    """

    INITIAL = "initial"
    EARLY_PLANNING = "early_planning"
    MID_PLANNING = "mid_planning"
    LATE_PLANNING = "late_planning"
    FINAL_DETAILS = "final_details"


class IntentClassification(BaseModel):
    """Full result of the Planner's intent analysis (§45).

    Produced by the IntentClassifier — consumed by the PlanBuilder
    to generate a deterministic ExecutionPlan.
    """

    intents: list[UserIntent] = Field(
        min_length=1,
        description="One or more detected intents (US-10 multi-intent support)",
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Overall confidence in the classification",
    )
    raw_user_message: str = Field(
        description="The original user message that was classified",
    )
    extracted_entities: dict[str, Any] = Field(
        default_factory=dict,
        description=(
            "Entities extracted from the message "
            "(e.g., budget_amount, vendor_category, wedding_date)"
        ),
    )
    requires_clarification: bool = Field(
        default=False,
        description="Whether the Planner should ask a clarifying question",
    )
    clarification_reason: Optional[str] = Field(
        default=None,
        description="Why clarification is needed (for the Planner's decision log)",
    )
    conversation_stage: ConversationStage = Field(
        default=ConversationStage.INITIAL,
        description="Detected planning stage based on state and message",
    )


# ══════════════════════════════════════════════════════════════════════════
# Execution Plan
# ══════════════════════════════════════════════════════════════════════════


class PlanStep(BaseModel):
    """A single step in the Planner's execution plan.

    Each step maps to one agent invocation. Steps can declare
    dependencies on other steps (by ``step_id``) for ordering.
    The Workflow Engine (§51) will execute steps respecting
    these dependencies.
    """

    step_id: str = Field(
        description="Unique identifier for this step within the plan",
    )
    agent_name: str = Field(
        description="The domain agent to dispatch (e.g., 'budget_agent')",
    )
    reason: str = Field(
        description="Why this agent is being dispatched (for observability)",
    )
    depends_on: list[str] = Field(
        default_factory=list,
        description="step_ids that must complete before this step runs",
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Extracted entities/context to pass to the agent",
    )


class ExecutionPlan(BaseModel):
    """Structured execution plan produced by the Planner (§45).

    This is the Planner's primary output — consumed by the Workflow
    Engine, which is responsible for actually executing it. The Planner
    never executes its own plan.
    """

    steps: list[PlanStep] = Field(
        default_factory=list,
        description="Ordered list of agent dispatch steps",
    )
    intents: list[UserIntent] = Field(
        default_factory=list,
        description="The classified intents that generated this plan",
    )
    conversation_stage: ConversationStage = Field(
        default=ConversationStage.INITIAL,
        description="Detected conversation stage",
    )

    @property
    def agent_names(self) -> list[str]:
        """Return the list of agents to dispatch, in step order."""
        return [step.agent_name for step in self.steps]

    @property
    def is_empty(self) -> bool:
        """Whether the plan has any steps."""
        return len(self.steps) == 0


class PlannerResult(BaseModel):
    """Complete output of the Planner Agent for a single turn (§45).

    Exactly one of these outcomes is produced:
    1. ``plan`` is set → the Workflow Engine should execute it.
    2. ``clarification_question`` is set → ask the user before proceeding.
    3. ``direct_response`` is set → the Planner handles this itself
       (greetings, out-of-scope messages) without dispatching any agent.
    """

    plan: Optional[ExecutionPlan] = Field(
        default=None,
        description="Execution plan for the Workflow Engine (when intents are clear)",
    )
    clarification_question: Optional[str] = Field(
        default=None,
        description="Question to ask the user when intent is ambiguous (§45)",
    )
    direct_response: Optional[str] = Field(
        default=None,
        description="Planner's own response (greetings, out-of-scope replies)",
    )
    intents: list[UserIntent] = Field(
        default_factory=list,
        description="Detected intents (even when clarification is needed)",
    )
    agents_dispatched: list[str] = Field(
        default_factory=list,
        description="Agent names from the plan (for state_slice write)",
    )

    @property
    def needs_clarification(self) -> bool:
        """Whether the Planner is asking a clarifying question."""
        return self.clarification_question is not None

    @property
    def has_plan(self) -> bool:
        """Whether the Planner produced an execution plan."""
        return self.plan is not None and not self.plan.is_empty

    @property
    def is_direct_response(self) -> bool:
        """Whether the Planner is responding directly (no agent dispatch)."""
        return self.direct_response is not None
