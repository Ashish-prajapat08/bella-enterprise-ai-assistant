"""Unit tests for the Planner Agent and intent classification (§58).

All tests use FakeIntentClassifier — zero network calls.
The LLMIntentClassifier's JSON parsing is tested with mock responses.

Test coverage:
- Planning result models (UserIntent, PlanStep, ExecutionPlan, PlannerResult)
- IntentClassification model validation
- ConversationStage detection (deterministic)
- FakeIntentClassifier scripted behavior
- LLMIntentClassifier response parsing (valid JSON, malformed, code fences)
- PlannerAgent greeting handling
- PlannerAgent out-of-scope handling
- PlannerAgent clarification on ambiguous intent
- PlannerAgent missing info detection (vendor needs category, timeline needs date)
- PlannerAgent single-intent planning (budget, vendor, timeline, knowledge)
- PlannerAgent multi-intent planning with dependency ordering
- PlannerAgent profile update handling
- PlannerAgent state slice declaration
- PlannerAgent implements Agent interface
"""

from __future__ import annotations

from datetime import date

import pytest

from bella.agents.base import Agent, StateSlice
from bella.memory.models import BudgetCategory, CoupleProfile, TodoItem
from bella.memory.state import ConversationState
from bella.orchestration.intent import (
    FakeIntentClassifier,
    IntentClassifier,
    LLMIntentClassifier,
)
from bella.orchestration.models import (
    ConversationStage,
    ExecutionPlan,
    INTENT_TO_AGENT,
    IntentClassification,
    PlannerResult,
    PlanStep,
    UserIntent,
)
from bella.orchestration.planner import PlannerAgent


# ── Helpers ──────────────────────────────────────────────────────────────


def _make_state(**kwargs) -> ConversationState:
    """Create a ConversationState with optional overrides."""
    return ConversationState(**kwargs)


def _make_classification(
    intents: list[UserIntent],
    *,
    confidence: float = 0.9,
    entities: dict | None = None,
    requires_clarification: bool = False,
    clarification_reason: str | None = None,
) -> IntentClassification:
    """Create an IntentClassification for testing."""
    return IntentClassification(
        intents=intents,
        confidence=confidence,
        raw_user_message="test message",
        extracted_entities=entities or {},
        requires_clarification=requires_clarification,
        clarification_reason=clarification_reason,
    )


def _make_planner(
    classifications: list[IntentClassification] | None = None,
) -> PlannerAgent:
    """Create a PlannerAgent with a FakeIntentClassifier."""
    classifier = FakeIntentClassifier(classifications=classifications)
    return PlannerAgent(intent_classifier=classifier)


# ══════════════════════════════════════════════════════════════════════════
# Model Tests
# ══════════════════════════════════════════════════════════════════════════


class TestUserIntent:
    """Verify UserIntent enum."""

    def test_all_intents_exist(self) -> None:
        expected = {
            "budget", "vendor", "timeline", "knowledge",
            "greeting", "profile_update", "clarification_needed",
            "out_of_scope",
        }
        actual = {i.value for i in UserIntent}
        assert actual == expected

    def test_intent_to_agent_mapping(self) -> None:
        assert INTENT_TO_AGENT[UserIntent.BUDGET] == "budget_agent"
        assert INTENT_TO_AGENT[UserIntent.VENDOR] == "vendor_agent"
        assert INTENT_TO_AGENT[UserIntent.TIMELINE] == "timeline_agent"
        assert INTENT_TO_AGENT[UserIntent.KNOWLEDGE] == "knowledge_agent"

    def test_non_domain_intents_not_in_mapping(self) -> None:
        assert UserIntent.GREETING not in INTENT_TO_AGENT
        assert UserIntent.OUT_OF_SCOPE not in INTENT_TO_AGENT
        assert UserIntent.CLARIFICATION_NEEDED not in INTENT_TO_AGENT


class TestConversationStage:
    """Verify ConversationStage enum."""

    def test_all_stages_exist(self) -> None:
        expected = {
            "initial", "early_planning", "mid_planning",
            "late_planning", "final_details",
        }
        actual = {s.value for s in ConversationStage}
        assert actual == expected


class TestIntentClassification:
    """Verify IntentClassification model."""

    def test_minimal_classification(self) -> None:
        c = _make_classification([UserIntent.BUDGET])
        assert c.intents == [UserIntent.BUDGET]
        assert c.confidence == 0.9
        assert not c.requires_clarification

    def test_multi_intent(self) -> None:
        c = _make_classification([UserIntent.BUDGET, UserIntent.VENDOR])
        assert len(c.intents) == 2

    def test_rejects_empty_intents(self) -> None:
        with pytest.raises(ValueError):
            IntentClassification(
                intents=[],
                confidence=0.5,
                raw_user_message="test",
            )

    def test_entities_extraction(self) -> None:
        c = _make_classification(
            [UserIntent.BUDGET],
            entities={"budget_amount": 2000000, "category": "photography"},
        )
        assert c.extracted_entities["budget_amount"] == 2000000


class TestPlanStep:
    """Verify PlanStep model."""

    def test_minimal_step(self) -> None:
        step = PlanStep(
            step_id="step_1",
            agent_name="budget_agent",
            reason="User wants budget management",
        )
        assert step.step_id == "step_1"
        assert step.depends_on == []
        assert step.parameters == {}

    def test_step_with_dependency(self) -> None:
        step = PlanStep(
            step_id="step_2",
            agent_name="vendor_agent",
            reason="User wants vendor recommendations",
            depends_on=["step_1"],
            parameters={"vendor_category": "photography"},
        )
        assert step.depends_on == ["step_1"]


class TestExecutionPlan:
    """Verify ExecutionPlan model."""

    def test_empty_plan(self) -> None:
        plan = ExecutionPlan()
        assert plan.is_empty
        assert plan.agent_names == []

    def test_plan_with_steps(self) -> None:
        plan = ExecutionPlan(
            steps=[
                PlanStep(step_id="s1", agent_name="budget_agent", reason="budget"),
                PlanStep(step_id="s2", agent_name="vendor_agent", reason="vendor"),
            ],
            intents=[UserIntent.BUDGET, UserIntent.VENDOR],
        )
        assert not plan.is_empty
        assert plan.agent_names == ["budget_agent", "vendor_agent"]


class TestPlannerResult:
    """Verify PlannerResult model."""

    def test_plan_result(self) -> None:
        result = PlannerResult(
            plan=ExecutionPlan(
                steps=[PlanStep(step_id="s1", agent_name="budget_agent", reason="r")],
            ),
            intents=[UserIntent.BUDGET],
            agents_dispatched=["budget_agent"],
        )
        assert result.has_plan
        assert not result.needs_clarification
        assert not result.is_direct_response

    def test_clarification_result(self) -> None:
        result = PlannerResult(
            clarification_question="What vendor type?",
            intents=[UserIntent.VENDOR],
        )
        assert result.needs_clarification
        assert not result.has_plan
        assert not result.is_direct_response

    def test_direct_response_result(self) -> None:
        result = PlannerResult(
            direct_response="Hello!",
            intents=[UserIntent.GREETING],
        )
        assert result.is_direct_response
        assert not result.has_plan
        assert not result.needs_clarification


# ══════════════════════════════════════════════════════════════════════════
# FakeIntentClassifier Tests
# ══════════════════════════════════════════════════════════════════════════


class TestFakeIntentClassifier:
    """Verify FakeIntentClassifier behavior."""

    @pytest.mark.asyncio
    async def test_returns_scripted_classification(self) -> None:
        c = _make_classification([UserIntent.BUDGET])
        classifier = FakeIntentClassifier(classifications=[c])
        result = await classifier.classify("set budget", _make_state())
        assert result.intents == [UserIntent.BUDGET]
        assert result.raw_user_message == "set budget"

    @pytest.mark.asyncio
    async def test_cycles_through_classifications(self) -> None:
        c1 = _make_classification([UserIntent.BUDGET])
        c2 = _make_classification([UserIntent.VENDOR])
        classifier = FakeIntentClassifier(classifications=[c1, c2])

        r1 = await classifier.classify("msg1", _make_state())
        r2 = await classifier.classify("msg2", _make_state())
        assert r1.intents == [UserIntent.BUDGET]
        assert r2.intents == [UserIntent.VENDOR]

    @pytest.mark.asyncio
    async def test_records_calls(self) -> None:
        classifier = FakeIntentClassifier()
        await classifier.classify("hello", _make_state())
        assert classifier.call_count == 1
        assert classifier.last_message == "hello"

    def test_implements_interface(self) -> None:
        assert isinstance(FakeIntentClassifier(), IntentClassifier)


# ══════════════════════════════════════════════════════════════════════════
# LLMIntentClassifier Parsing Tests
# ══════════════════════════════════════════════════════════════════════════


class TestLLMIntentClassifierParsing:
    """Verify the LLM response parsing logic (no real API calls)."""

    def _parse(self, raw: str) -> IntentClassification:
        """Helper to test _parse_response directly."""
        from bella.llm.fake import FakeLLMGateway

        classifier = LLMIntentClassifier(gateway=FakeLLMGateway())
        return classifier._parse_response(raw, "test message", _make_state())

    def test_valid_json(self) -> None:
        raw = '{"intents": ["budget"], "confidence": 0.95, "extracted_entities": {"budget_amount": 2000000}, "requires_clarification": false, "clarification_reason": null}'
        result = self._parse(raw)
        assert result.intents == [UserIntent.BUDGET]
        assert result.confidence == 0.95
        assert result.extracted_entities["budget_amount"] == 2000000

    def test_multi_intent_json(self) -> None:
        raw = '{"intents": ["budget", "vendor"], "confidence": 0.85, "extracted_entities": {"budget_amount": 2000000, "vendor_category": "photographer"}, "requires_clarification": false}'
        result = self._parse(raw)
        assert result.intents == [UserIntent.BUDGET, UserIntent.VENDOR]

    def test_code_fenced_json(self) -> None:
        raw = '```json\n{"intents": ["greeting"], "confidence": 1.0, "extracted_entities": {}, "requires_clarification": false}\n```'
        result = self._parse(raw)
        assert result.intents == [UserIntent.GREETING]

    def test_malformed_json_falls_back(self) -> None:
        raw = "this is not JSON at all"
        result = self._parse(raw)
        assert result.intents == [UserIntent.CLARIFICATION_NEEDED]
        assert result.requires_clarification is True
        assert result.confidence == 0.0

    def test_missing_fields_use_defaults(self) -> None:
        raw = '{"intents": ["knowledge"]}'
        result = self._parse(raw)
        assert result.intents == [UserIntent.KNOWLEDGE]
        assert result.confidence == 0.5  # default
        assert result.extracted_entities == {}

    def test_confidence_clamped(self) -> None:
        raw = '{"intents": ["budget"], "confidence": 1.5}'
        result = self._parse(raw)
        assert result.confidence == 1.0  # clamped

    def test_negative_confidence_clamped(self) -> None:
        raw = '{"intents": ["budget"], "confidence": -0.5}'
        result = self._parse(raw)
        assert result.confidence == 0.0  # clamped


# ══════════════════════════════════════════════════════════════════════════
# ConversationStage Detection Tests
# ══════════════════════════════════════════════════════════════════════════


class TestConversationStageDetection:
    """Verify deterministic stage detection from state."""

    def test_empty_state_is_initial(self) -> None:
        from bella.llm.fake import FakeLLMGateway

        classifier = LLMIntentClassifier(gateway=FakeLLMGateway())
        stage = classifier._detect_stage(_make_state())
        assert stage == ConversationStage.INITIAL

    def test_date_only_is_early_planning(self) -> None:
        from bella.llm.fake import FakeLLMGateway

        classifier = LLMIntentClassifier(gateway=FakeLLMGateway())
        state = _make_state(
            couple_profile=CoupleProfile(wedding_date=date(2026, 12, 15))
        )
        stage = classifier._detect_stage(state)
        assert stage == ConversationStage.EARLY_PLANNING

    def test_budget_set_is_mid_planning(self) -> None:
        from bella.llm.fake import FakeLLMGateway

        classifier = LLMIntentClassifier(gateway=FakeLLMGateway())
        state = _make_state(
            budget_state=[
                BudgetCategory(
                    id="b1", session_id="s1", category_name="Photography",
                    allocated_amount=100000.0, spent_amount=0.0,
                )
            ]
        )
        stage = classifier._detect_stage(state)
        assert stage == ConversationStage.MID_PLANNING


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Interface Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerAgentInterface:
    """Verify PlannerAgent implements the Agent contract."""

    def test_implements_agent_interface(self) -> None:
        planner = _make_planner()
        assert isinstance(planner, Agent)

    def test_name(self) -> None:
        planner = _make_planner()
        assert planner.name == "planner"

    def test_responsibility_is_one_sentence(self) -> None:
        planner = _make_planner()
        assert len(planner.responsibility) > 0
        # Should be a single sentence (may have one period at end)
        assert planner.responsibility.count(".") <= 1

    def test_allowed_tools_is_empty(self) -> None:
        planner = _make_planner()
        assert planner.allowed_tools == []

    def test_state_slice_reads_all(self) -> None:
        planner = _make_planner()
        expected_reads = {
            "session_id", "turn_count", "trace_id",
            "couple_profile", "budget_state", "todo_state",
            "vendor_matches", "citations",
            "agents_dispatched", "merged_reply_draft",
        }
        assert planner.state_slice.reads == expected_reads

    def test_state_slice_writes_only_planner_fields(self) -> None:
        planner = _make_planner()
        assert planner.state_slice.writes == {
            "agents_dispatched", "merged_reply_draft",
        }


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Greeting Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerGreeting:
    """Verify the Planner handles greetings directly."""

    @pytest.mark.asyncio
    async def test_greeting_returns_direct_response(self) -> None:
        planner = _make_planner([
            _make_classification([UserIntent.GREETING]),
        ])
        result = await planner.plan("Hello!", _make_state())
        assert result.is_direct_response
        assert not result.has_plan
        assert "BELLA" in result.direct_response

    @pytest.mark.asyncio
    async def test_greeting_does_not_dispatch_agents(self) -> None:
        planner = _make_planner([
            _make_classification([UserIntent.GREETING]),
        ])
        result = await planner.plan("Hi there", _make_state())
        assert result.agents_dispatched == []


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Out-of-Scope Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerOutOfScope:
    """Verify the Planner handles out-of-scope requests."""

    @pytest.mark.asyncio
    async def test_out_of_scope_returns_direct_response(self) -> None:
        planner = _make_planner([
            _make_classification([UserIntent.OUT_OF_SCOPE]),
        ])
        result = await planner.plan("What's the weather?", _make_state())
        assert result.is_direct_response
        assert "outside" in result.direct_response.lower()


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Clarification Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerClarification:
    """Verify the Planner asks clarifying questions when needed (§45)."""

    @pytest.mark.asyncio
    async def test_ambiguous_intent_asks_clarification(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.CLARIFICATION_NEEDED],
                requires_clarification=True,
                clarification_reason="Cannot determine intent",
            ),
        ])
        result = await planner.plan("help me", _make_state())
        assert result.needs_clarification
        assert result.clarification_question is not None
        assert not result.has_plan

    @pytest.mark.asyncio
    async def test_vendor_without_category_or_budget_asks_clarification(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.VENDOR],
                entities={},  # no category, no budget
            ),
        ])
        result = await planner.plan("find me a vendor", _make_state())
        assert result.needs_clarification
        assert "vendor" in result.clarification_question.lower()

    @pytest.mark.asyncio
    async def test_timeline_without_date_asks_clarification(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.TIMELINE],
                entities={},  # no wedding_date
            ),
        ])
        result = await planner.plan("make me a timeline", _make_state())
        assert result.needs_clarification
        assert "date" in result.clarification_question.lower()

    @pytest.mark.asyncio
    async def test_timeline_with_existing_date_does_not_ask(self) -> None:
        planner = _make_planner([
            _make_classification([UserIntent.TIMELINE]),
        ])
        state = _make_state(
            couple_profile=CoupleProfile(wedding_date=date(2026, 12, 15))
        )
        result = await planner.plan("create a timeline", state)
        assert result.has_plan
        assert not result.needs_clarification

    @pytest.mark.asyncio
    async def test_vendor_with_category_does_not_ask(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.VENDOR],
                entities={"vendor_category": "photography"},
            ),
        ])
        result = await planner.plan("find a photographer", _make_state())
        assert result.has_plan
        assert not result.needs_clarification


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Single-Intent Planning Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerSingleIntent:
    """Verify single-intent execution plan generation."""

    @pytest.mark.asyncio
    async def test_budget_intent_dispatches_budget_agent(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.BUDGET],
                entities={"budget_amount": 2000000},
            ),
        ])
        result = await planner.plan("Set my budget to 20 lakhs", _make_state())
        assert result.has_plan
        assert result.plan.agent_names == ["budget_agent"]
        assert result.agents_dispatched == ["budget_agent"]

    @pytest.mark.asyncio
    async def test_vendor_intent_dispatches_vendor_agent(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.VENDOR],
                entities={"vendor_category": "photographer"},
            ),
        ])
        result = await planner.plan("find a photographer", _make_state())
        assert result.has_plan
        assert result.plan.agent_names == ["vendor_agent"]

    @pytest.mark.asyncio
    async def test_timeline_intent_dispatches_timeline_agent(self) -> None:
        planner = _make_planner([
            _make_classification([UserIntent.TIMELINE]),
        ])
        state = _make_state(
            couple_profile=CoupleProfile(wedding_date=date(2026, 12, 15))
        )
        result = await planner.plan("create a todo list", state)
        assert result.has_plan
        assert result.plan.agent_names == ["timeline_agent"]

    @pytest.mark.asyncio
    async def test_knowledge_intent_dispatches_knowledge_agent(self) -> None:
        planner = _make_planner([
            _make_classification([UserIntent.KNOWLEDGE]),
        ])
        result = await planner.plan("what should I know about venues?", _make_state())
        assert result.has_plan
        assert result.plan.agent_names == ["knowledge_agent"]

    @pytest.mark.asyncio
    async def test_plan_step_has_reason(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.BUDGET],
                entities={"budget_amount": 2000000},
            ),
        ])
        result = await planner.plan("set budget", _make_state())
        assert len(result.plan.steps) == 1
        assert "budget" in result.plan.steps[0].reason.lower()

    @pytest.mark.asyncio
    async def test_plan_step_extracts_relevant_params(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.BUDGET],
                entities={
                    "budget_amount": 2000000,
                    "vendor_category": "photographer",  # irrelevant for budget
                },
            ),
        ])
        result = await planner.plan("budget 20L", _make_state())
        step = result.plan.steps[0]
        assert "budget_amount" in step.parameters
        assert "vendor_category" not in step.parameters  # filtered out


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Multi-Intent Planning Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerMultiIntent:
    """Verify multi-intent planning with dependency ordering (US-10)."""

    @pytest.mark.asyncio
    async def test_budget_and_vendor_ordered_correctly(self) -> None:
        """Budget must run before Vendor (vendor reads budget constraints)."""
        planner = _make_planner([
            _make_classification(
                [UserIntent.BUDGET, UserIntent.VENDOR],
                entities={
                    "budget_amount": 2000000,
                    "vendor_category": "photographer",
                },
            ),
        ])
        result = await planner.plan(
            "20 lakh budget, find a photographer", _make_state()
        )
        assert result.has_plan
        assert result.plan.agent_names == ["budget_agent", "vendor_agent"]

    @pytest.mark.asyncio
    async def test_vendor_depends_on_budget(self) -> None:
        """Vendor step should declare dependency on budget step."""
        planner = _make_planner([
            _make_classification(
                [UserIntent.BUDGET, UserIntent.VENDOR],
                entities={
                    "budget_amount": 2000000,
                    "vendor_category": "photographer",
                },
            ),
        ])
        result = await planner.plan(
            "20 lakh budget and find photographer", _make_state()
        )
        vendor_step = result.plan.steps[1]
        budget_step = result.plan.steps[0]
        assert budget_step.step_id in vendor_step.depends_on

    @pytest.mark.asyncio
    async def test_three_intents_ordered(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.VENDOR, UserIntent.BUDGET, UserIntent.TIMELINE],
                entities={
                    "budget_amount": 2000000,
                    "vendor_category": "photographer",
                },
            ),
        ])
        state = _make_state(
            couple_profile=CoupleProfile(wedding_date=date(2026, 12, 15))
        )
        result = await planner.plan(
            "budget, vendors, and timeline please", state
        )
        assert result.plan.agent_names == [
            "budget_agent", "vendor_agent", "timeline_agent"
        ]

    @pytest.mark.asyncio
    async def test_multi_intent_dispatches_all_agents(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.BUDGET, UserIntent.KNOWLEDGE],
                entities={"budget_amount": 2000000},
            ),
        ])
        result = await planner.plan("set budget and give me tips", _make_state())
        assert set(result.agents_dispatched) == {"budget_agent", "knowledge_agent"}

    @pytest.mark.asyncio
    async def test_independent_intents_have_no_dependency(self) -> None:
        """Timeline and Knowledge are independent — no depends_on."""
        planner = _make_planner([
            _make_classification(
                [UserIntent.TIMELINE, UserIntent.KNOWLEDGE],
            ),
        ])
        state = _make_state(
            couple_profile=CoupleProfile(wedding_date=date(2026, 12, 15))
        )
        result = await planner.plan("timeline and tips", state)
        # Neither step should depend on the other (only vendor→budget is a dependency)
        knowledge_step = [s for s in result.plan.steps if s.agent_name == "knowledge_agent"][0]
        assert knowledge_step.depends_on == []


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Profile Update Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerProfileUpdate:
    """Verify profile update intent handling."""

    @pytest.mark.asyncio
    async def test_profile_update_creates_planner_step(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.PROFILE_UPDATE],
                entities={"wedding_date": "2026-12-15", "location": "Mumbai"},
            ),
        ])
        result = await planner.plan("My wedding is Dec 15 in Mumbai", _make_state())
        assert result.has_plan
        # Profile update step uses agent_name="planner" (handled by Planner itself)
        assert result.plan.steps[0].agent_name == "planner"

    @pytest.mark.asyncio
    async def test_profile_update_with_domain_intent(self) -> None:
        """Profile update + budget intent → both in plan."""
        planner = _make_planner([
            _make_classification(
                [UserIntent.PROFILE_UPDATE, UserIntent.BUDGET],
                entities={
                    "wedding_date": "2026-12-15",
                    "budget_amount": 2000000,
                },
            ),
        ])
        result = await planner.plan(
            "My wedding is Dec 15, budget 20L", _make_state()
        )
        assert result.has_plan
        assert len(result.plan.steps) == 2
        assert result.plan.steps[0].agent_name == "planner"  # profile first
        assert result.plan.steps[1].agent_name == "budget_agent"


# ══════════════════════════════════════════════════════════════════════════
# PlannerAgent Conversation Stage Tests
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerConversationStage:
    """Verify conversation stage is passed through to the plan."""

    @pytest.mark.asyncio
    async def test_plan_carries_conversation_stage(self) -> None:
        planner = _make_planner([
            _make_classification(
                [UserIntent.BUDGET],
                entities={"budget_amount": 2000000},
            ),
        ])
        result = await planner.plan("set budget", _make_state())
        assert result.plan.conversation_stage == ConversationStage.INITIAL


# ══════════════════════════════════════════════════════════════════════════
# Edge Cases
# ══════════════════════════════════════════════════════════════════════════


class TestPlannerEdgeCases:
    """Verify edge case handling."""

    @pytest.mark.asyncio
    async def test_vendor_with_existing_budget_does_not_ask_for_budget(self) -> None:
        """If budget state already exists, don't ask for budget info."""
        planner = _make_planner([
            _make_classification(
                [UserIntent.VENDOR],
                entities={},  # no vendor_category, no budget
            ),
        ])
        state = _make_state(
            budget_state=[
                BudgetCategory(
                    id="b1", session_id="s1", category_name="Photography",
                    allocated_amount=100000.0, spent=0.0,
                )
            ]
        )
        # Has budget in state → vendor can proceed (but no category)
        # This should still ask for category
        result = await planner.plan("find vendors", state)
        # With existing budget but no category, it should still clarify
        assert result.needs_clarification

    @pytest.mark.asyncio
    async def test_timeline_with_existing_todos_does_not_ask_date(self) -> None:
        """If todos already exist, don't require a wedding date."""
        planner = _make_planner([
            _make_classification([UserIntent.TIMELINE]),
        ])
        state = _make_state(
            todo_state=[
                TodoItem(
                    id="t1", session_id="s1", title="Book venue",
                    status="pending",
                )
            ]
        )
        result = await planner.plan("update my timeline", state)
        assert result.has_plan
        assert not result.needs_clarification
