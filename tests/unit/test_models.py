"""Unit tests for bella.memory.models — domain model validation (§30, §58).

Validates:
- All domain models can be constructed with valid data
- Required field enforcement
- Validation constraints (ranges, enums, etc.)
- Serialization round-trips (model_dump / model_validate)
- Vendor price range consistency
- Enum completeness
"""

from datetime import date, datetime

import pytest

from bella.memory.models import (
    AuditLogEntry,
    BudgetCategory,
    Citation,
    ConversationTurn,
    CoupleProfile,
    EvalRun,
    KnowledgeDocument,
    PromptVersion,
    PromptVersionStatus,
    ScoreBreakdown,
    Session,
    SessionStatus,
    Speaker,
    StyleProfile,
    TodoItem,
    TodoStatus,
    Vendor,
    VendorCategory,
    VendorMatchCache,
)


# ── StyleProfile ─────────────────────────────────────────────────────────


class TestStyleProfile:
    """Verify StyleProfile model (§15)."""

    def test_defaults_to_empty_lists(self) -> None:
        sp = StyleProfile()
        assert sp.aesthetic_tags == []
        assert sp.color_palette == []

    def test_accepts_tags_and_palette(self) -> None:
        sp = StyleProfile(
            aesthetic_tags=["boho", "rustic"],
            color_palette=["#FFD700", "sage green"],
        )
        assert len(sp.aesthetic_tags) == 2
        assert "boho" in sp.aesthetic_tags

    def test_serialization_roundtrip(self) -> None:
        sp = StyleProfile(aesthetic_tags=["modern"], color_palette=["navy"])
        data = sp.model_dump()
        restored = StyleProfile.model_validate(data)
        assert restored == sp


# ── CoupleProfile ────────────────────────────────────────────────────────


class TestCoupleProfile:
    """Verify CoupleProfile model (§15, §53)."""

    def test_all_fields_optional_by_default(self) -> None:
        cp = CoupleProfile()
        assert cp.names is None
        assert cp.wedding_date is None
        assert cp.total_budget is None
        assert cp.location is None
        assert isinstance(cp.style_profile, StyleProfile)

    def test_accepts_all_fields(self) -> None:
        cp = CoupleProfile(
            names="Alice & Bob",
            wedding_date=date(2027, 6, 15),
            total_budget=50000.0,
            location="New York",
            style_profile=StyleProfile(aesthetic_tags=["classic"]),
        )
        assert cp.names == "Alice & Bob"
        assert cp.total_budget == 50000.0

    def test_total_budget_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            CoupleProfile(total_budget=-1000.0)

    def test_total_budget_accepts_zero(self) -> None:
        cp = CoupleProfile(total_budget=0.0)
        assert cp.total_budget == 0.0

    def test_serialization_roundtrip(self) -> None:
        cp = CoupleProfile(
            names="Test Couple",
            wedding_date=date(2027, 9, 1),
            total_budget=30000.0,
        )
        data = cp.model_dump()
        restored = CoupleProfile.model_validate(data)
        assert restored.names == cp.names
        assert restored.wedding_date == cp.wedding_date
        assert restored.total_budget == cp.total_budget


# ── BudgetCategory ───────────────────────────────────────────────────────


class TestBudgetCategory:
    """Verify BudgetCategory model (§15, §29)."""

    def test_construction_with_required_fields(self) -> None:
        bc = BudgetCategory(
            session_id="s1",
            category_name="photography",
            allocated_amount=5000.0,
        )
        assert bc.category_name == "photography"
        assert bc.allocated_amount == 5000.0
        assert bc.spent_amount == 0.0
        assert bc.vendor_ref is None
        assert bc.id  # auto-generated

    def test_allocated_amount_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            BudgetCategory(
                session_id="s1",
                category_name="venue",
                allocated_amount=-100.0,
            )

    def test_spent_amount_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            BudgetCategory(
                session_id="s1",
                category_name="venue",
                allocated_amount=1000.0,
                spent_amount=-50.0,
            )

    def test_vendor_ref_nullable(self) -> None:
        bc = BudgetCategory(
            session_id="s1",
            category_name="catering",
            allocated_amount=8000.0,
            vendor_ref="v123",
        )
        assert bc.vendor_ref == "v123"


# ── Vendor ───────────────────────────────────────────────────────────────


class TestVendor:
    """Verify Vendor model (§15)."""

    def test_valid_construction(self) -> None:
        v = Vendor(
            category=VendorCategory.PHOTOGRAPHY,
            name="Jane's Photography",
            price_range_low=2000.0,
            price_range_high=5000.0,
            location="Brooklyn, NY",
            rating=4.8,
        )
        assert v.name == "Jane's Photography"
        assert v.category == VendorCategory.PHOTOGRAPHY

    def test_price_range_high_must_ge_low(self) -> None:
        with pytest.raises(ValueError, match="price_range_high"):
            Vendor(
                category=VendorCategory.VENUE,
                name="Test Venue",
                price_range_low=10000.0,
                price_range_high=5000.0,
                location="Manhattan",
                rating=4.0,
            )

    def test_rating_rejects_above_5(self) -> None:
        with pytest.raises(ValueError):
            Vendor(
                category=VendorCategory.FLORIST,
                name="Test Florist",
                price_range_low=500.0,
                price_range_high=1500.0,
                location="Queens",
                rating=5.5,
            )

    def test_rating_rejects_negative(self) -> None:
        with pytest.raises(ValueError):
            Vendor(
                category=VendorCategory.CATERING,
                name="Test Caterer",
                price_range_low=3000.0,
                price_range_high=8000.0,
                location="Bronx",
                rating=-1.0,
            )

    def test_all_vendor_categories_exist(self) -> None:
        expected = {"photography", "florist", "venue", "catering", "cake", "dress"}
        actual = {c.value for c in VendorCategory}
        assert actual == expected


# ── ScoreBreakdown ───────────────────────────────────────────────────────


class TestScoreBreakdown:
    """Verify ScoreBreakdown model (BR-5)."""

    def test_valid_construction(self) -> None:
        sb = ScoreBreakdown(budget_fit=0.9, style_fit=0.8, location_fit=0.7)
        assert sb.relationship_bonus == 0.0  # default

    def test_rejects_out_of_range(self) -> None:
        with pytest.raises(ValueError):
            ScoreBreakdown(budget_fit=1.5, style_fit=0.8, location_fit=0.7)


# ── VendorMatchCache ─────────────────────────────────────────────────────


class TestVendorMatchCache:
    """Verify VendorMatchCache model (§29)."""

    def test_valid_construction(self) -> None:
        vmc = VendorMatchCache(
            session_id="s1",
            vendor_id="v1",
            match_score=0.85,
            score_breakdown=ScoreBreakdown(
                budget_fit=0.9, style_fit=0.8, location_fit=0.85
            ),
        )
        assert vmc.match_score == 0.85
        assert vmc.computed_at is not None

    def test_match_score_rejects_above_one(self) -> None:
        with pytest.raises(ValueError):
            VendorMatchCache(
                session_id="s1",
                vendor_id="v1",
                match_score=1.5,
                score_breakdown=ScoreBreakdown(
                    budget_fit=0.5, style_fit=0.5, location_fit=0.5
                ),
            )


# ── TodoItem ─────────────────────────────────────────────────────────────


class TestTodoItem:
    """Verify TodoItem model (§15, §29)."""

    def test_defaults(self) -> None:
        item = TodoItem(session_id="s1", title="Book venue")
        assert item.status == TodoStatus.PENDING
        assert item.depends_on == []
        assert item.due_date is None
        assert item.category is None

    def test_with_dependencies(self) -> None:
        item = TodoItem(
            session_id="s1",
            title="Send invitations",
            depends_on=["todo-1", "todo-2"],
            due_date=date(2027, 2, 1),
        )
        assert len(item.depends_on) == 2

    def test_all_statuses_exist(self) -> None:
        expected = {"pending", "in_progress", "completed", "skipped"}
        actual = {s.value for s in TodoStatus}
        assert actual == expected


# ── ConversationTurn ─────────────────────────────────────────────────────


class TestConversationTurn:
    """Verify ConversationTurn model (§15, §29)."""

    def test_user_turn(self) -> None:
        turn = ConversationTurn(
            session_id="s1",
            speaker=Speaker.USER,
            content="I need a photographer",
        )
        assert turn.speaker == Speaker.USER
        assert turn.agents_dispatched == []
        assert turn.timestamp is not None

    def test_system_turn_with_agents(self) -> None:
        turn = ConversationTurn(
            session_id="s1",
            speaker=Speaker.SYSTEM,
            content="I found three photographers for you.",
            agents_dispatched=["vendor_agent", "budget_agent"],
            trace_id="trace-123",
        )
        assert len(turn.agents_dispatched) == 2
        assert turn.trace_id == "trace-123"


# ── KnowledgeDocument ────────────────────────────────────────────────────


class TestKnowledgeDocument:
    """Verify KnowledgeDocument model (§15)."""

    def test_valid_construction(self) -> None:
        doc = KnowledgeDocument(
            title="Venue Booking Guide",
            body="Book your venue 9-12 months before...",
            tags=["venue", "booking"],
            source="internal",
            publish_context="12-months-out",
        )
        assert doc.title == "Venue Booking Guide"
        assert doc.publish_context == "12-months-out"


# ── Citation ─────────────────────────────────────────────────────────────


class TestCitation:
    """Verify Citation model (§28)."""

    def test_valid_construction(self) -> None:
        c = Citation(document_id="d1", title="Guide", relevance_score=0.92)
        assert c.relevance_score == 0.92

    def test_rejects_invalid_score(self) -> None:
        with pytest.raises(ValueError):
            Citation(document_id="d1", title="Guide", relevance_score=1.5)


# ── PromptVersion ────────────────────────────────────────────────────────


class TestPromptVersion:
    """Verify PromptVersion model (§29, §42)."""

    def test_default_status_is_proposed(self) -> None:
        pv = PromptVersion(
            agent_owner="budget_agent",
            version_number=1,
            content_ref="prompts/versions/budget_agent_v1.md",
            rationale="Initial prompt",
        )
        assert pv.status == PromptVersionStatus.PROPOSED
        assert pv.eval_score is None

    def test_version_number_must_be_positive(self) -> None:
        with pytest.raises(ValueError):
            PromptVersion(
                agent_owner="vendor_agent",
                version_number=0,
                content_ref="prompts/versions/vendor_v0.md",
                rationale="Invalid version",
            )

    def test_all_statuses_exist(self) -> None:
        expected = {"proposed", "evaluated", "active", "discarded"}
        actual = {s.value for s in PromptVersionStatus}
        assert actual == expected


# ── EvalRun ──────────────────────────────────────────────────────────────


class TestEvalRun:
    """Verify EvalRun model (§29, §37)."""

    def test_valid_construction(self) -> None:
        er = EvalRun(
            prompt_version_id="pv1",
            golden_set_version="v1.0",
            score_breakdown={"task_completion": 0.9, "groundedness": 0.85},
            passed_gate=True,
        )
        assert er.passed_gate is True
        assert er.score_breakdown["task_completion"] == 0.9

    def test_prompt_version_id_nullable(self) -> None:
        er = EvalRun(
            golden_set_version="v1.0",
            score_breakdown={},
            passed_gate=False,
        )
        assert er.prompt_version_id is None


# ── AuditLogEntry ────────────────────────────────────────────────────────


class TestAuditLogEntry:
    """Verify AuditLogEntry model (§29)."""

    def test_valid_construction(self) -> None:
        entry = AuditLogEntry(
            session_id="s1",
            event_type="agent_handoff",
            payload={"from": "planner", "to": "budget_agent"},
            trace_id="trace-456",
        )
        assert entry.event_type == "agent_handoff"
        assert entry.payload["from"] == "planner"

    def test_session_id_nullable(self) -> None:
        entry = AuditLogEntry(
            event_type="system_startup",
            payload={"version": "0.1.0"},
        )
        assert entry.session_id is None


# ── Session ──────────────────────────────────────────────────────────────


class TestSession:
    """Verify Session model (§29, §54)."""

    def test_default_status_is_active(self) -> None:
        s = Session()
        assert s.status == SessionStatus.ACTIVE
        assert isinstance(s.couple_profile, CoupleProfile)
        assert s.id  # auto-generated
        assert s.created_at is not None
        assert s.last_active_at is not None

    def test_all_statuses_exist(self) -> None:
        expected = {"active", "idle", "closed", "reflected"}
        actual = {s.value for s in SessionStatus}
        assert actual == expected

    def test_serialization_roundtrip(self) -> None:
        s = Session(
            couple_profile=CoupleProfile(names="Test", total_budget=25000.0),
        )
        data = s.model_dump()
        restored = Session.model_validate(data)
        assert restored.couple_profile.names == "Test"
        assert restored.couple_profile.total_budget == 25000.0
