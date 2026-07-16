""" classification — user message → structured intents (§45).

This module separates the LLM-dependent part of planning (understanding
natural language) from the deterministic part (mapping intents to agents).

Two implementations:

1. **LLMIntentClassifier** — uses the LLM Gateway to parse user messages
   into structured intents with entity extraction. This is where the LLM
   is used; the rest of planning is deterministic (EG-5).

2. **FakeIntentClassifier** — returns scripted classifications for
   zero-network unit testing (§58, EG-4).

The IntentClassifier interface allows the Planner to be tested without
any LLM dependency — swap in FakeIntentClassifier via DI (§33).
"""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any, Optional

from bella.llm.base import LLMGateway
from bella.llm.models import LLMMessage, LLMRequest, MessageRole
from bella.memory.state import ConversationState
from bella.orchestration.models import (
    ConversationStage,
    IntentClassification,
    UserIntent,
)

logger = logging.getLogger(__name__)

# ── System prompt for intent classification ──────────────────────────────
# This is the default prompt. Per §42, prompts will eventually be versioned
# file artifacts managed by the prompt registry. For now, this default is
# injectable via the constructor so it can be overridden without code changes.

_DEFAULT_INTENT_SYSTEM_PROMPT = """\
You are the intent classifier for BELLA, a wedding planning assistant.

Analyze the user's message and return a JSON object with these fields:
- "intents": array of intent strings from: "budget", "vendor", "timeline", "knowledge", "greeting", "profile_update", "clarification_needed", "out_of_scope"
- "confidence": float 0.0 to 1.0
- "extracted_entities": object with any detected entities (budget_amount, category, vendor_category, wedding_date, location, style, guest_count, action, etc.)
- "requires_clarification": boolean — true only if the intent is genuinely ambiguous
- "clarification_reason": string or null — why clarification is needed

Rules:
- A message can have MULTIPLE intents (e.g., "set my budget to 20L and find a photographer" → ["profile_update", "vendor"])
- "profile_update" is for sharing or updating personal details: name, wedding date, wedding location, style preferences, OR setting/changing the total wedding budget ceiling. Examples: "my budget is 20 lakh", "set my budget to 15L", "our wedding is in Mumbai", "wedding date is Dec 12". Always extract the value as an entity (budget_amount, wedding_date, location, style, etc.). If the user asks to VIEW a profile detail (e.g. "Where is my wedding?", "When is my wedding?", "What style is my wedding?"), extract intent "profile_update", set action="view" and requested_info to the field name (wedding_date, location, style). Do NOT set requires_clarification=true for viewing.
- "budget" is ONLY for budget analysis, review, allocation, transfers, or recommendations AFTER a total budget is known. Examples: "show my budget summary", "recommend budget allocations", "check overallocation", "allocate 2L to photography", "move 50k from catering to photography". For recommendation requests, extract action="recommend". For transfers/reallocations, extract action="reallocate" along with "category_from" and "category_to" explicitly (e.g. category_from="catering", category_to="photography").
- "vendor" is strictly for finding, searching, or comparing vendors, NOT for adding them to a to-do list.
- "timeline" is for managing the todo list and reminders (e.g., "add to todo list", "remind me to..."), even if the task mentions a vendor. Extract the task into a "todo_title" entity. If the user asks to view or show their todo list, extract an "action" entity with value "list". If the user asks for timeline health ("am I on track", "how is my timeline"), extract an "action" entity with value "health". If the user asks to mark a task complete, extract action="complete" and todo_title with the task title.
- "knowledge" is for asking for articles, general wedding advice, checklists, or reading material (e.g., "suggest articles", "give me a wedding checklist", "what are tips for a destination wedding"). It is NOT for budget calculations or vendor searches. If asking for articles about a topic (like budgeting), the intent is ONLY "knowledge", not "budget". Extract the subject into a "topic" entity.
- "greeting" is for hello/hi/how are you type messages
- "clarification_needed" is ONLY when intent is genuinely ambiguous — do NOT use it if you can infer the intent
- "out_of_scope" is for requests unrelated to wedding planning
- Extract ALL mentioned entities even if the intent is unclear

Key distinctions:
- "Set my budget to 20 lakh" → ["profile_update"], budget_amount="20 lakh"  (saves the ceiling)
- "Show budget summary" → ["budget"]  (no budget_amount needed)
- "Recommend budget allocation" → ["budget"], action="recommend"  (needs saved budget)
- "Allocate 2L to photography" → ["budget"], category="photography", budget_amount="2 lakh"
- "Move 50k from catering to photography" → ["budget"], action="reallocate", budget_amount="50k", category_from="catering", category_to="photography"
- "Give me wedding tips" → ["knowledge"]

Respond with ONLY the JSON object, no other text.
"""


class IntentClassifier(ABC):
    """Contract for intent classification implementations."""

    @abstractmethod
    async def classify(
        self,
        user_message: str,
        state: ConversationState,
    ) -> IntentClassification:
        """Classify a user message into structured intents.

        Args:
            user_message: The raw user input.
            state: Current conversation state (for context — e.g., if
                the user says "add 5 lakhs more", the classifier needs
                to know a budget discussion is in progress).

        Returns:
            IntentClassification with detected intents and entities.
        """


class LLMIntentClassifier(IntentClassifier):
    """LLM-based intent classifier using the LLM Gateway (§45).

    Uses the LLM to parse natural language into structured intents.
    The system prompt is injectable for testability and future
    prompt versioning (§42).
    """

    def __init__(
        self,
        gateway: LLMGateway,
        *,
        system_prompt: str = _DEFAULT_INTENT_SYSTEM_PROMPT,
        temperature: float = 0.1,
    ) -> None:
        self._gateway = gateway
        self._system_prompt = system_prompt
        self._temperature = temperature

    async def classify(
        self,
        user_message: str,
        state: ConversationState,
    ) -> IntentClassification:
        """Classify using the LLM Gateway."""
        # Build context summary from state
        context_parts: list[str] = []
        if state.budget_state:
            context_parts.append(
                f"Active budget with {len(state.budget_state)} categories"
            )
        if state.todo_state:
            context_parts.append(f"{len(state.todo_state)} todo items")
        if state.couple_profile.wedding_date:
            context_parts.append(
                f"Wedding date: {state.couple_profile.wedding_date}"
            )
        if state.couple_profile.total_budget is not None:
            context_parts.append(
                f"Total budget: {state.couple_profile.total_budget}"
            )

        context_str = "; ".join(context_parts) if context_parts else "New session"

        user_prompt = (
            f"Current context: {context_str}\n"
            f"Turn {state.turn_count + 1}.\n\n"
            f"User message: {user_message}"
        )

        request = LLMRequest(
            messages=[
                LLMMessage(role=MessageRole.SYSTEM, content=self._system_prompt),
                LLMMessage(role=MessageRole.USER, content=user_prompt),
            ],
            temperature=self._temperature,
            max_tokens=512,
        )

        response = await self._gateway.complete(request)

        return self._parse_response(response.content, user_message, state)

    def _parse_response(
        self,
        raw: str,
        user_message: str,
        state: ConversationState,
    ) -> IntentClassification:
        """Parse the LLM's JSON response into an IntentClassification.

        Falls back to CLARIFICATION_NEEDED if parsing fails — never
        crashes the turn (§34).
        """
        try:
            # Strip markdown code fences if present
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
                if cleaned.endswith("```"):
                    cleaned = cleaned[: -len("```")]
                cleaned = cleaned.strip()
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:].strip()

            data = json.loads(cleaned)

            intents = [
                UserIntent(i) for i in data.get("intents", ["clarification_needed"])
            ]
            confidence = float(data.get("confidence", 0.5))
            entities = data.get("extracted_entities", {})
            requires_clarification = data.get("requires_clarification", False)
            clarification_reason = data.get("clarification_reason")

            return IntentClassification(
                intents=intents,
                confidence=min(max(confidence, 0.0), 1.0),
                raw_user_message=user_message,
                extracted_entities=entities,
                requires_clarification=requires_clarification,
                clarification_reason=clarification_reason,
                conversation_stage=self._detect_stage(state),
            )

        except (json.JSONDecodeError, ValueError, KeyError) as e:
            logger.warning(
                "Failed to parse intent classification response: %s. "
                "Falling back to clarification_needed.",
                e,
            )
            return IntentClassification(
                intents=[UserIntent.CLARIFICATION_NEEDED],
                confidence=0.0,
                raw_user_message=user_message,
                requires_clarification=True,
                clarification_reason=f"Intent classification parsing failed: {e}",
                conversation_stage=self._detect_stage(state),
            )

    @staticmethod
    def _detect_stage(state: ConversationState) -> ConversationStage:
        """Detect the conversation stage from state (deterministic)."""
        has_budget = len(state.budget_state) > 0
        has_todos = len(state.todo_state) > 0
        has_vendors = len(state.vendor_matches) > 0
        has_date = state.couple_profile.wedding_date is not None

        if not has_budget and not has_todos and not has_date:
            return ConversationStage.INITIAL
        if has_date and not has_budget:
            return ConversationStage.EARLY_PLANNING
        if has_budget and not has_vendors:
            return ConversationStage.MID_PLANNING
        if has_vendors and has_todos:
            return ConversationStage.LATE_PLANNING
        return ConversationStage.EARLY_PLANNING


class FakeIntentClassifier(IntentClassifier):
    """Deterministic intent classifier for unit testing (§58, EG-4).

    Returns scripted classifications. Cycles through the list
    when exhausted.
    """

    def __init__(
        self,
        classifications: list[IntentClassification] | None = None,
    ) -> None:
        self._classifications = classifications or [
            IntentClassification(
                intents=[UserIntent.GREETING],
                confidence=1.0,
                raw_user_message="",
            )
        ]
        self._index = 0
        self._calls: list[tuple[str, ConversationState]] = []

    async def classify(
        self,
        user_message: str,
        state: ConversationState,
    ) -> IntentClassification:
        """Return the next scripted classification."""
        self._calls.append((user_message, state))
        result = self._classifications[self._index % len(self._classifications)]
        # Update raw_user_message to match the actual input
        result = result.model_copy(update={"raw_user_message": user_message})
        self._index += 1
        return result

    @property
    def call_count(self) -> int:
        """Number of classify() calls."""
        return len(self._calls)

    @property
    def last_message(self) -> Optional[str]:
        """The last user message classified."""
        return self._calls[-1][0] if self._calls else None

    def reset(self) -> None:
        """Clear call history and reset index."""
        self._calls.clear()
        self._index = 0
