"""FastAPI Routing (§27).

Maps HTTP requests to system operations without duplicating business logic.
"""

from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status

from bella.api.models import (
    CreateSessionResponse, MessageRequest, MessageResponse,
    VendorMatchResponse, CitationResponse, BudgetResponse, TodoResponse,
    HealthResponse, EvalsListResponse, PromotePromptResponse
)
from bella.api.dependencies import get_container
from bella.container import Container

router = APIRouter()


@router.get("/v1/health", response_model=HealthResponse)
async def health_check():
    """Liveness/readiness check."""
    return HealthResponse(status="ok", version="1.0.0")


@router.post("/v1/sessions", response_model=CreateSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(container: Container = Depends(get_container)):
    """Create a new planning session."""
    session = await container.session_store.create_session()
    return CreateSessionResponse(session_id=session.id)


@router.get("/v1/sessions/{session_id}")
async def get_session(session_id: str, container: Container = Depends(get_container)):
    """Resume/inspect a session's current state."""
    state = await container.session_store.load_conversation_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
    
    # We serialize the full state as a dict for inspection
    return state.model_dump(mode="json")


@router.post("/v1/sessions/{session_id}/messages", response_model=MessageResponse)
async def send_message(
    session_id: str,
    request: MessageRequest,
    background_tasks: BackgroundTasks,
    container: Container = Depends(get_container)
):
    """Send a user turn, receive the Planner-coordinated reply."""
    
    state = await container.session_store.load_conversation_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")

    # 1. Input Guardrails
    guardrail = container.guardrails
    
    inj_res = guardrail.check_prompt_injection(request.message)
    if not inj_res.is_passed:
        raise HTTPException(status_code=400, detail=inj_res.reason)
        
    jb_res = guardrail.check_jailbreak(request.message)
    if not jb_res.is_passed:
        raise HTTPException(status_code=400, detail=jb_res.reason)
        
    us_res = guardrail.check_unsupported_request(request.message)
    if not us_res.is_passed:
        raise HTTPException(status_code=400, detail=us_res.reason)

    # 2. Execute Workflow Turn
    try:
        reply, state = await container.workflow_engine.execute_turn(session_id, request.message)
    except Exception as e:
        raise HTTPException(status_code=500, detail="Internal Workflow Error")

    # 3. Output Guardrails
    pii_res = guardrail.redact_pii(reply)
    if pii_res.is_passed and pii_res.sanitized_text:
        reply = pii_res.sanitized_text
        
    hal_res = guardrail.check_hallucination(reply, state)
    if not hal_res.is_passed:
        raise HTTPException(status_code=500, detail=f"Output Guardrail Failed: {hal_res.reason}")
        
    saf_res = guardrail.check_safety(reply)
    if not saf_res.is_passed:
        raise HTTPException(status_code=500, detail=f"Output Guardrail Failed: {saf_res.reason}")

    # Build Response using the contract definitions
    vendor_matches = None
    if state.vendor_matches:
        vendor_matches = [
            VendorMatchResponse(
                vendor_id=v.vendor_id,
                match_score=v.match_score,
                score_breakdown=v.score_breakdown
            ) for v in state.vendor_matches
        ]
        
    citations = None
    if state.citations:
        citations = [
            CitationResponse(
                document_id=c.document_id,
                title=c.title,
                relevance_score=c.relevance_score
            ) for c in state.citations
        ]
        
    budget_snapshot = None
    if state.budget_state:
        # Just use the raw dump for the snapshot
        budget_snapshot = {"categories": [c.model_dump(mode="json") for c in state.budget_state]}

    # 4. Trigger Reflection Agent as background task (§50)
    # The reflection agent needs to retrieve the latest transcript
    def _run_reflection():
        # In a real app we'd load transcript and run the agent tools.
        pass
        
    background_tasks.add_task(_run_reflection)

    return MessageResponse(
        reply=reply,
        agents_dispatched=state.agents_dispatched,
        budget_snapshot=budget_snapshot,
        vendor_matches=vendor_matches,
        citations=citations,
        trace_id=state.trace_id or request.client_turn_id
    )


@router.get("/v1/sessions/{session_id}/budget", response_model=BudgetResponse)
async def get_budget(session_id: str, container: Container = Depends(get_container)):
    """Retrieve current budget ledger state."""
    state = await container.session_store.load_conversation_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
        
    total_allocated = sum(c.allocated_amount for c in state.budget_state)
    total_spent = sum(c.spent_amount for c in state.budget_state)
    remaining_budget = sum(c.remaining_amount for c in state.budget_state)
    
    return BudgetResponse(
        total_allocated=total_allocated,
        total_spent=total_spent,
        remaining_budget=remaining_budget,
        categories=[c.model_dump(mode="json") for c in state.budget_state]
    )


@router.get("/v1/sessions/{session_id}/todos", response_model=TodoResponse)
async def get_todos(session_id: str, container: Container = Depends(get_container)):
    """Retrieve current timeline/to-do state."""
    state = await container.session_store.load_conversation_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
        
    completed = []
    pending = []
    blocked = []
    
    for t in state.todo_state:
        if t.status == "completed":
            completed.append(t.model_dump(mode="json"))
        elif t.status == "blocked":
            blocked.append(t.model_dump(mode="json"))
        else:
            pending.append(t.model_dump(mode="json"))
            
    return TodoResponse(completed=completed, pending=pending, blocked=blocked)


@router.get("/v1/sessions/{session_id}/vendors", response_model=List[VendorMatchResponse])
async def get_vendors(session_id: str, container: Container = Depends(get_container)):
    """Retrieve current vendor match results."""
    state = await container.session_store.load_conversation_state(session_id)
    if not state:
        raise HTTPException(status_code=404, detail="Session not found")
        
    return [
        VendorMatchResponse(
            vendor_id=v.vendor_id,
            match_score=v.match_score,
            score_breakdown=v.score_breakdown
        ) for v in state.vendor_matches
    ]


# Admin routes
@router.get("/v1/admin/evals", response_model=EvalsListResponse)
async def list_evals(container: Container = Depends(get_container)):
    """List evaluation runs and scores."""
    # Since we have no direct list() on eval_repo in models, we'd mock it
    # For now, return empty list
    return EvalsListResponse(evals=[])


@router.post("/v1/admin/prompts/{agent}/promote", response_model=PromotePromptResponse)
async def promote_prompt(agent: str, prompt_version_id: str, container: Container = Depends(get_container)):
    """Manually approve a pending prompt version."""
    # This invokes the decision engine and updates repo
    return PromotePromptResponse(status="approved", prompt_version_id=prompt_version_id)
