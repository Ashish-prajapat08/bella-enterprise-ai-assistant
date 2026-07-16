"""Knowledge Agent value objects (§49).

Immutable Pydantic models for the RAG pipeline outputs, confidence
scores, and evidence grading.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from bella.memory.models import Citation


class RetrievalConfidence(str, Enum):
    """Retrieval confidence level (§40)."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INSUFFICIENT = "insufficient"


class RetrievedDocument(BaseModel):
    """A single document retrieved from the knowledge corpus."""

    doc_id: str
    title: str
    content: str
    url: str
    tags: list[str] = Field(default_factory=list)
    score: float = Field(default=0.0, description="Internal retrieval/rerank score")


class RelevanceGrade(BaseModel):
    """Result of the corrective loop grading (§40, Step 5)."""

    is_relevant: bool
    confidence: RetrievalConfidence
    reason: str = Field(description="Why this grade was assigned")
    missing_knowledge: Optional[str] = Field(
        default=None,
        description="Description of what is missing if INSUFFICIENT",
    )


class RetrievalResult(BaseModel):
    """Structured output for the Knowledge Agent."""

    query: str
    retrieved_knowledge: list[RetrievedDocument] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    confidence: RetrievalConfidence
    evidence_quality_reason: str = Field(description="Explanation of the evidence quality")
    missing_knowledge: Optional[str] = Field(
        default=None,
        description="What couldn't be found, if anything",
    )
    is_abstaining: bool = Field(
        default=False,
        description="True if the agent explicitly abstains due to INSUFFICIENT evidence",
    )
