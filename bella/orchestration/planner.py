"""Planner Agent — the brain of the orchestration layer (§45).

The Planner decides *what should happen this turn*. It:

1. Classifies user intent (via IntentClassifier — LLM for NL, deterministic for planning)
2. Inspects ConversationState for missing information
3. Generates clarification questions when intent is ambiguous
4. Builds a deterministic ExecutionPlan mapping intents → agent dispatch steps
5. Produces a PlannerResult for the Workflow Engine to execute

The Planner NEVER:
- Calculates budgets (Budget Agent)
- Searches vendors (Vendor Agent)
- Modifies timelines (Timeline Agent)
- Answers knowledge questions (Knowledge Agent)
- Executes its own plan (Workflow Engine)

State slice (§53):
- Reads: full ConversationState
- Writes: ``agents_dispatched``, ``merged_reply_draft`` only
"""

from __future__ import annotations

import logging
from typing import Any

from bella.agents.base import Agent, StateSlice
from bella.memory.state import ConversationState
from bella.orchestration.intent import IntentClassifier
from bella.orchestration.models import (
    ConversationStage,
    ExecutionPlan,
    INTENT_TO_AGENT,
    IntentClassification,
    PlannerResult,
    PlanStep,
    UserIntent,
)

logger = logging.getLogger(__name__)


class PlannerAgent(Agent):
    """Planner Agent — decomposes user intent into execution plans (§45).

    Injected dependencies (§33):
    - ``intent_classifier``: Parses user messages into structured intents.

    The Planner is the only agent that reads the full ConversationState
    but writes only ``agents_dispatched`` and ``merged_reply_draft`` (§53).
    Its ``allowed_tools`` is empty — it dispatches via the Workflow Engine,
    never calling domain tools directly (§45).
    """

    def __init__(self, intent_classifier: IntentClassifier) -> None:
        self._classifier = intent_classifier

    # ── Agent interface ──────────────────────────────────────────────

    @property
    def name(self) -> str:
        """Return 'planner'."""
        return "planner"

    @property
    def responsibility(self) -> str:
        """Single-sentence responsibility (§25)."""
        return (
            "Determine user intent, decompose multi-part requests, "
            "decide which domain agents must act, and produce a "
            "structured execution plan."
        )

    @property
    def allowed_tools(self) -> list[str]:
        """The Planner has no direct tools — it dispatches via the Workflow Engine (§45)."""
        return []

    @property
    def state_slice(self) -> StateSlice:
        """Reads full state; writes agents_dispatched and merged_reply_draft (§53)."""
        return StateSlice(
            reads=frozenset({
                "session_id", "turn_count", "trace_id",
                "couple_profile", "budget_state", "todo_state",
                "vendor_matches", "citations",
                "agents_dispatched", "merged_reply_draft",
            }),
            writes=frozenset({"agents_dispatched", "merged_reply_draft"}),
        )

    # ── Planning ─────────────────────────────────────────────────────

    async def plan(
        self,
        user_message: str,
        state: ConversationState,
    ) -> PlannerResult:
        """Analyze user message and produce a planning result.

        This is the Planner's primary method. It:
        1. Classifies the user's intent
        2. Checks for missing information
        3. Builds an execution plan or asks for clarification

        Returns:
            PlannerResult — exactly one of plan, clarification, or
            direct_response will be set.
        """
        logger.info(
            "Planner: analyzing turn %d (session=%s)",
            state.turn_count + 1,
            state.session_id,
        )

        # Step 1: Classify intent
        classification = await self._classifier.classify(user_message, state)

        logger.info(
            "Planner: classified intents=%s confidence=%.2f",
            [i.value for i in classification.intents],
            classification.confidence,
        )
        logger.info("RAW extracted_entities: %s", classification.extracted_entities)
        
        # Step 2: Handle non-dispatch intents
        if self._is_greeting(classification):
            return self._handle_greeting(classification)

        if self._is_out_of_scope(classification):
            return self._handle_out_of_scope(classification)

        # Step 3: Check for clarification needs
        if classification.requires_clarification:
            return self._handle_clarification(classification, state)

        # Step 4: Check for missing critical information
        missing_info = self._check_missing_info(classification, state)
        if missing_info is not None:
            return PlannerResult(
                clarification_question=missing_info,
                intents=classification.intents,
            )

        # Step 5: Build execution plan
        plan = self._build_plan(classification, state)

        return PlannerResult(
            plan=plan,
            intents=classification.intents,
            agents_dispatched=plan.agent_names,
        )

    # ── Intent handling ──────────────────────────────────────────────

    @staticmethod
    def _is_greeting(classification: IntentClassification) -> bool:
        """Check if the user's message is a greeting."""
        return (
            len(classification.intents) == 1
            and classification.intents[0] == UserIntent.GREETING
        )

    @staticmethod
    def _is_out_of_scope(classification: IntentClassification) -> bool:
        """Check if the user's message is out of scope."""
        return (
            len(classification.intents) == 1
            and classification.intents[0] == UserIntent.OUT_OF_SCOPE
        )

    @staticmethod
    def _handle_greeting(classification: IntentClassification) -> PlannerResult:
        """Handle a greeting — respond directly, no agent dispatch."""
        return PlannerResult(
            direct_response=(
                "Hello! I'm BELLA, your wedding planning assistant. "
                "I can help you with budgets, vendor recommendations, "
                "timelines, and planning advice. How can I help you today?"
            ),
            intents=[UserIntent.GREETING],
        )

    @staticmethod
    def _handle_out_of_scope(classification: IntentClassification) -> PlannerResult:
        """Handle out-of-scope requests — politely decline."""
        return PlannerResult(
            direct_response=(
                "I appreciate the question, but that's outside my area of "
                "expertise. I'm focused on helping with wedding planning — "
                "budgets, vendor recommendations, timelines, and planning "
                "advice. Is there anything wedding-related I can help with?"
            ),
            intents=[UserIntent.OUT_OF_SCOPE],
        )

    @staticmethod
    def _handle_clarification(
        classification: IntentClassification,
        state: ConversationState,
    ) -> PlannerResult:
        """Handle ambiguous intent — ask a targeted clarifying question (§45)."""
        reason = classification.clarification_reason or "unclear intent"
        question = (
            f"I want to make sure I help you in the right way. "
            f"Could you clarify what you'd like help with? "
            f"For example, I can help with budgeting, finding vendors, "
            f"creating a timeline, or answering planning questions."
        )

        logger.info("Planner: requesting clarification — %s", reason)

        return PlannerResult(
            clarification_question=question,
            intents=classification.intents,
        )

    # ── Missing information detection ────────────────────────────────

    @staticmethod
    def _check_missing_info(
        classification: IntentClassification,
        state: ConversationState,
    ) -> str | None:
        """Check if critical information is missing for the requested intents.

        Returns a clarification question if info is missing, None otherwise.
        This is deterministic state inspection — no LLM involved (EG-5).
        """
        intents = classification.intents
        entities = classification.extracted_entities

        # Vendor search needs at least a category to know what to search
        if UserIntent.VENDOR in intents:
            has_category = "vendor_category" in entities
            if not has_category:
                return (
                    "I'd love to help find vendors! Could you tell me "
                    "what type of vendor you're looking for (photographer, "
                    "florist, venue, etc.)?"
                )

        # Timeline needs a wedding date, unless explicitly adding a todo
        if UserIntent.TIMELINE in intents:
            has_date = (
                state.couple_profile.wedding_date is not None
                or "wedding_date" in entities
            )
            is_adding_todo = "todo_title" in entities
            if not has_date and len(state.todo_state) == 0 and not is_adding_todo:
                return (
                    "To create a timeline, I'll need your wedding date. "
                    "When is your wedding?"
                )

        return None

    # ── Plan building ────────────────────────────────────────────────

    def _build_plan(
        self,
        classification: IntentClassification,
        state: ConversationState,
    ) -> ExecutionPlan:
        """Build a deterministic execution plan from classified intents (EG-5).

        Maps each domain intent to an agent dispatch step. Orders steps
        by dependency: budget before vendor (vendor needs budget context),
        profile updates first.
        """
        steps: list[PlanStep] = []
        step_counter = 0

        # Determine which agents to dispatch
        domain_intents = [
            i for i in classification.intents
            if i in INTENT_TO_AGENT
        ]

        # Handle profile updates as a state update (no agent dispatch)
        if UserIntent.PROFILE_UPDATE in classification.intents:
            step_counter += 1
            steps.append(PlanStep(
                step_id=f"step_{step_counter}",
                agent_name="planner",
                reason="Update couple profile from extracted entities",
                parameters=classification.extracted_entities,
            ))

        # Sort domain intents by execution priority
        ordered = self._order_intents(domain_intents)

        previous_step_id: str | None = None
        for intent in ordered:
            agent_name = INTENT_TO_AGENT[intent]
            step_counter += 1
            step_id = f"step_{step_counter}"

            # Determine dependencies
            depends_on: list[str] = []
            if previous_step_id is not None and self._needs_dependency(intent, ordered):
                depends_on = [previous_step_id]

            params = self._extract_step_params(
                intent, classification.extracted_entities
            )

            # For explicit recommendation requests (action="recommend") where the user
            # hasn't stated a new budget amount: inject total_budget from profile so
            # RecommendAllocationsTool has the required parameter. Only do this for
            # action="recommend" — never for summary or other budget queries, which
            # must fall through to get_budget_summary (the default route).
            if intent == UserIntent.BUDGET:
                if params.get("action") == "recommend":
                    if "total_budget" not in params and "budget_amount" not in params:
                        if state.couple_profile.total_budget is not None:
                            params["total_budget"] = state.couple_profile.total_budget

            step = PlanStep(
                step_id=step_id,
                agent_name=agent_name,
                reason=self._step_reason(intent, classification),
                depends_on=depends_on,
                parameters=params,
            )
            logger.info("PlanStep.parameters: %s", step.parameters)
            steps.append(step)

            previous_step_id = step_id

            if intent == UserIntent.BUDGET:
                entities = classification.extracted_entities
                v_cat = entities.get("vendor_category")
                c_budget = entities.get(f"{v_cat}_budget") if v_cat else None
                if v_cat and c_budget:
                    step_counter += 1
                    sec_step_id = f"step_{step_counter}"
                    sec_step = PlanStep(
                        step_id=sec_step_id,
                        agent_name=agent_name,
                        reason=f"Update {v_cat} budget",
                        depends_on=[step_id],
                        parameters={"category": v_cat, "budget_amount": c_budget}
                    )
                    logger.info("PlanStep.parameters: %s", sec_step.parameters)
                    steps.append(sec_step)
                    previous_step_id = sec_step_id

        return ExecutionPlan(
            steps=steps,
            intents=classification.intents,
            conversation_stage=classification.conversation_stage,
        )

    @staticmethod
    def _order_intents(intents: list[UserIntent]) -> list[UserIntent]:
        """Order domain intents by execution priority.

        Priority: budget → vendor → timeline → knowledge.
        Budget must run before vendor (vendor reads budget constraints).
        """
        priority: dict[UserIntent, int] = {
            UserIntent.BUDGET: 0,
            UserIntent.VENDOR: 1,
            UserIntent.TIMELINE: 2,
            UserIntent.KNOWLEDGE: 3,
        }
        return sorted(intents, key=lambda i: priority.get(i, 99))

    @staticmethod
    def _needs_dependency(
        intent: UserIntent,
        all_intents: list[UserIntent],
    ) -> bool:
        """Determine if a step depends on a preceding step.

        Vendor depends on Budget (vendor reads budget state).
        Other intents are independent.
        """
        if intent == UserIntent.VENDOR and UserIntent.BUDGET in all_intents:
            return True
        return False

    @staticmethod
    def _step_reason(
        intent: UserIntent,
        classification: IntentClassification,
    ) -> str:
        """Generate a human-readable reason for this step."""
        reasons: dict[UserIntent, str] = {
            UserIntent.BUDGET: "User wants budget management",
            UserIntent.VENDOR: "User wants vendor recommendations",
            UserIntent.TIMELINE: "User wants timeline/todo management",
            UserIntent.KNOWLEDGE: "User wants planning advice or information",
        }
        return reasons.get(intent, f"User intent: {intent.value}")

    @staticmethod
    def _extract_step_params(
        intent: UserIntent,
        entities: dict[str, Any],
    ) -> dict[str, Any]:
        """Extract relevant parameters for a specific agent from entities.

        Each agent only receives entities relevant to its domain —
        prevents leaking unnecessary context across agent boundaries.
        """
        agent_entity_keys: dict[UserIntent, list[str]] = {
            UserIntent.BUDGET: [
                "budget_amount", "total_budget", "category",
                "allocated", "spent", "action", 
                "category_from", "category_to"
            ],
            UserIntent.VENDOR: [
                "vendor_category", "location", "style",
                "max_budget", "min_budget",
            ],
            UserIntent.TIMELINE: [
                "wedding_date", "todo_title", "due_date",
                "milestone", "task", "action",
            ],
            UserIntent.KNOWLEDGE: [
                "topic", "question", "planning_stage",
            ],
        }

        relevant_keys = agent_entity_keys.get(intent, [])
        return {k: v for k, v in entities.items() if k in relevant_keys}
