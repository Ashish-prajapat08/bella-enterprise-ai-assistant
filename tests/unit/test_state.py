"""Unit tests for bella.memory.state — ConversationState (§53, §58).

Validates:
- Default construction produces correct empty state
- All fields have correct types and defaults
- Field ownership documentation matches §53
"""

from bella.memory.models import (
    BudgetCategory,
    Citation,
    CoupleProfile,
    TodoItem,
    VendorMatchCache,
    ScoreBreakdown,
)
from bella.memory.state import ConversationState


class TestConversationStateDefaults:
    """Verify ConversationState default construction (§53)."""

    def test_session_id_is_generated(self) -> None:
        state = ConversationState()
        assert state.session_id  # non-empty string
        assert isinstance(state.session_id, str)

    def test_turn_count_starts_at_zero(self) -> None:
        state = ConversationState()
        assert state.turn_count == 0

    def test_trace_id_is_none(self) -> None:
        state = ConversationState()
        assert state.trace_id is None

    def test_couple_profile_is_empty(self) -> None:
        state = ConversationState()
        assert isinstance(state.couple_profile, CoupleProfile)
        assert state.couple_profile.names is None

    def test_agents_dispatched_is_empty(self) -> None:
        state = ConversationState()
        assert state.agents_dispatched == []

    def test_merged_reply_draft_is_none(self) -> None:
        state = ConversationState()
        assert state.merged_reply_draft is None

    def test_budget_state_is_empty(self) -> None:
        state = ConversationState()
        assert state.budget_state == []

    def test_todo_state_is_empty(self) -> None:
        state = ConversationState()
        assert state.todo_state == []

    def test_vendor_matches_is_empty(self) -> None:
        state = ConversationState()
        assert state.vendor_matches == []

    def test_citations_is_empty(self) -> None:
        state = ConversationState()
        assert state.citations == []


class TestConversationStatePopulated:
    """Verify ConversationState with populated fields."""

    def test_with_budget_state(self) -> None:
        bc = BudgetCategory(
            session_id="s1", category_name="venue", allocated_amount=15000.0
        )
        state = ConversationState(session_id="s1", budget_state=[bc])
        assert len(state.budget_state) == 1
        assert state.budget_state[0].category_name == "venue"

    def test_with_todo_state(self) -> None:
        item = TodoItem(session_id="s1", title="Book venue")
        state = ConversationState(session_id="s1", todo_state=[item])
        assert len(state.todo_state) == 1

    def test_with_vendor_matches(self) -> None:
        match = VendorMatchCache(
            session_id="s1",
            vendor_id="v1",
            match_score=0.85,
            score_breakdown=ScoreBreakdown(
                budget_fit=0.9, style_fit=0.8, location_fit=0.85
            ),
        )
        state = ConversationState(session_id="s1", vendor_matches=[match])
        assert len(state.vendor_matches) == 1

    def test_with_citations(self) -> None:
        c = Citation(document_id="d1", title="Guide", relevance_score=0.9)
        state = ConversationState(session_id="s1", citations=[c])
        assert len(state.citations) == 1

    def test_serialization_roundtrip(self) -> None:
        state = ConversationState(
            session_id="s1",
            turn_count=3,
            couple_profile=CoupleProfile(names="Alice & Bob", total_budget=50000.0),
            agents_dispatched=["vendor_agent"],
            merged_reply_draft="Here are your options...",
        )
        data = state.model_dump()
        restored = ConversationState.model_validate(data)
        assert restored.session_id == "s1"
        assert restored.turn_count == 3
        assert restored.couple_profile.names == "Alice & Bob"
        assert restored.merged_reply_draft == "Here are your options..."
