"""FastAPI Request/Response Models (§27, §28).

Contracts are strictly defined here. Internal domain models
are mapped to these externally-facing contracts.
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class CreateSessionResponse(BaseModel):
    session_id: str = Field(description="Unique session identifier")


class MessageRequest(BaseModel):
    message: str = Field(description="Raw user utterance")
    client_turn_id: str = Field(description="Idempotency key supplied by the caller")


class VendorMatchResponse(BaseModel):
    vendor_id: str
    match_score: float
    score_breakdown: Dict[str, Any]


class CitationResponse(BaseModel):
    document_id: str
    title: str
    relevance_score: float


class MessageResponse(BaseModel):
    reply: str = Field(description="Natural-language response merged across dispatched agents")
    agents_dispatched: List[str] = Field(description="Which domain agents acted this turn")
    budget_snapshot: Optional[Dict[str, Any]] = Field(default=None, description="Current totals")
    vendor_matches: Optional[List[VendorMatchResponse]] = Field(default=None)
    citations: Optional[List[CitationResponse]] = Field(default=None)
    trace_id: str = Field(description="Correlation ID for this turn, for observability lookup")


class BudgetResponse(BaseModel):
    total_allocated: float
    total_spent: float
    remaining_budget: float
    categories: List[Dict[str, Any]]


class TodoResponse(BaseModel):
    completed: List[Dict[str, Any]]
    pending: List[Dict[str, Any]]
    blocked: List[Dict[str, Any]]


class EvalRecordResponse(BaseModel):
    eval_id: str
    prompt_version_id: Optional[str]
    score_breakdown: Dict[str, float]
    passed_gate: bool


class EvalsListResponse(BaseModel):
    evals: List[EvalRecordResponse]


class PromotePromptResponse(BaseModel):
    status: str
    prompt_version_id: str


class HealthResponse(BaseModel):
    status: str = Field(default="ok")
    version: str = Field(default="1.0.0")
