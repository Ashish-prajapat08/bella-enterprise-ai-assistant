"""Deterministic retrieval engine (RAG pipeline) (§40, §39).

Provides the 5-stage pipeline:
1. Query transformation
2. Hybrid retrieval (Mock Dense + Sparse BM25 -> RRF)
3. Re-ranking (Cross-encoder mock)
4. Context grading (Corrective loop)
5. Graph lookup (Vendor relationships)

Zero-network, pure Python deterministic implementation.
"""

from __future__ import annotations

import math
import re
from typing import Optional

from bella.agents.knowledge.models import (
    RelevanceGrade,
    RetrievalConfidence,
    RetrievedDocument,
)

# ══════════════════════════════════════════════════════════════════════════
# Mock Knowledge Corpus (§39)
# ══════════════════════════════════════════════════════════════════════════

CORPUS = [
    RetrievedDocument(
        doc_id="doc_budget_1",
        title="Indian Wedding Budget Averages",
        content="An average Indian wedding in a metro city costs between $30,000 and $50,000. Key expenses include Venue (30%), Catering (20%), and Jewelry (15%).",
        url="https://bella.example.com/budget-averages",
        tags=["budget", "planning"],
    ),
    RetrievedDocument(
        doc_id="doc_timeline_1",
        title="12-Month Timeline",
        content="At 12 months out, you should finalize your guest list and book your primary venue.",
        url="https://bella.example.com/timeline-12m",
        tags=["timeline", "venue", "12-months-out"],
    ),
    RetrievedDocument(
        doc_id="doc_timeline_2",
        title="6-Month Timeline",
        content="At 6 months out, hire the caterer, photographer, and finalize the decorator.",
        url="https://bella.example.com/timeline-6m",
        tags=["timeline", "vendor", "6-months-out"],
    ),
    RetrievedDocument(
        doc_id="doc_style_1",
        title="Rustic Wedding Decor",
        content="Rustic weddings feature wooden accents, mason jars, string lights, and wildflower centerpieces.",
        url="https://bella.example.com/style-rustic",
        tags=["style", "decor", "rustic"],
    ),
    RetrievedDocument(
        doc_id="doc_checklist_1",
        title="Wedding Checklist",
        content="A comprehensive wedding checklist includes setting a budget, booking a venue, hiring a photographer, choosing catering, and sending out invitations. Don't forget to get your marriage license!",
        url="https://bella.example.com/wedding-checklist",
        tags=["checklist", "planning", "tasks"],
    ),
    RetrievedDocument(
        doc_id="doc_timeline_3",
        title="Wedding Planning Timeline",
        content="Start planning 12-18 months in advance. 12 months: venue and budget. 9 months: vendors and dress. 6 months: invitations and rings. 3 months: details and final fittings. 1 month: final payments and timelines.",
        url="https://bella.example.com/planning-timeline",
        tags=["timeline", "planning", "schedule"],
    ),
    RetrievedDocument(
        doc_id="doc_guestlist_1",
        title="Guest List Planning",
        content="Start by determining your venue capacity and budget per head. Create an A-list (must-haves) and a B-list (if space allows). Be firm on plus-ones and children policies early on.",
        url="https://bella.example.com/guest-list-planning",
        tags=["guest list", "planning", "attendees"],
    ),
    RetrievedDocument(
        doc_id="doc_budget_2",
        title="Budget Planning Basics",
        content="Allocate 40-50% for reception (venue, food, drinks), 10-15% for photography/videography, 10% for attire, 10% for decor/flowers, and keep a 10-15% buffer for unexpected expenses.",
        url="https://bella.example.com/budget-basics",
        tags=["budget", "planning", "finance"],
    ),
    RetrievedDocument(
        doc_id="doc_venue_1",
        title="Venue Selection Guide",
        content="Before visiting venues, know your estimated guest count and budget. Ask about what is included (tables, chairs, linens), preferred vendor lists, curfew times, and backup plans for outdoor spaces.",
        url="https://bella.example.com/venue-guide",
        tags=["venue", "location", "planning"],
    ),
]

# Mock Graph for Vendor/Style Relationships (§39)
# Format: node_id -> list of adjacent node_ids
RELATIONSHIP_GRAPH = {
    "style:rustic": ["vendor:photographer:earthy_tones", "vendor:decor:vintage_props"],
    "vendor:venue:barn_house": ["style:rustic", "vendor:caterer:farm_to_table"],
    "vendor:caterer:farm_to_table": ["vendor:venue:barn_house"],
}


# ══════════════════════════════════════════════════════════════════════════
# 1. Query Transformation
# ══════════════════════════════════════════════════════════════════════════

def decompose_query(query: str) -> list[str]:
    """Decompose a complex query into sub-queries (§40, Step 1)."""
    # Simple deterministic split on "and" / commas for demonstration.
    parts = re.split(r'\b(?:and|also|,)\b', query, flags=re.IGNORECASE)
    cleaned = [p.strip() for p in parts if p.strip()]
    return cleaned if cleaned else [query]


# ══════════════════════════════════════════════════════════════════════════
# 2. Hybrid Retrieval (Dense + Sparse) & RRF
# ══════════════════════════════════════════════════════════════════════════

def _sparse_search(query: str, k: int = 3) -> list[RetrievedDocument]:
    """Mock BM25 keyword search."""
    terms = set(query.lower().split())
    scored = []
    for doc in CORPUS:
        doc_terms = set(doc.content.lower().split() + doc.title.lower().split())
        overlap = len(terms & doc_terms)
        if overlap > 0:
            doc_copy = doc.model_copy()
            doc_copy.score = float(overlap)
            scored.append(doc_copy)
    return sorted(scored, key=lambda d: d.score, reverse=True)[:k]


def _dense_search(query: str, k: int = 3) -> list[RetrievedDocument]:
    """Mock Vector similarity search via tag intersection."""
    terms = set(query.lower().split())
    scored = []
    for doc in CORPUS:
        doc_tags = {t.lower() for t in doc.tags}
        overlap = len(terms & doc_tags)
        # Add a base score for being a 'dense' semantic match
        if overlap > 0:
            doc_copy = doc.model_copy()
            doc_copy.score = float(overlap) + 0.5
            scored.append(doc_copy)
    return sorted(scored, key=lambda d: d.score, reverse=True)[:k]


def retrieve_hybrid(query: str, top_k: int = 3) -> list[RetrievedDocument]:
    """Hybrid retrieval with Reciprocal Rank Fusion (§40, Step 2)."""
    sub_queries = decompose_query(query)
    
    rrf_scores: dict[str, float] = {}
    doc_map: dict[str, RetrievedDocument] = {}
    k_rrf = 60 # standard RRF constant

    for sq in sub_queries:
        sparse_docs = _sparse_search(sq, k=5)
        dense_docs = _dense_search(sq, k=5)
        
        # Apply RRF
        for rank, doc in enumerate(sparse_docs):
            doc_map[doc.doc_id] = doc
            rrf_scores[doc.doc_id] = rrf_scores.get(doc.doc_id, 0.0) + 1.0 / (k_rrf + rank + 1)
            
        for rank, doc in enumerate(dense_docs):
            doc_map[doc.doc_id] = doc
            rrf_scores[doc.doc_id] = rrf_scores.get(doc.doc_id, 0.0) + 1.0 / (k_rrf + rank + 1)

    # Convert back to list and sort by RRF
    fused = []
    for doc_id, score in rrf_scores.items():
        doc = doc_map[doc_id].model_copy()
        doc.score = score
        fused.append(doc)
        
    return sorted(fused, key=lambda d: d.score, reverse=True)[:top_k]


# ══════════════════════════════════════════════════════════════════════════
# 3. Re-ranking
# ══════════════════════════════════════════════════════════════════════════

def rerank_candidates(query: str, docs: list[RetrievedDocument]) -> list[RetrievedDocument]:
    """Cross-encoder mock for precision re-ranking (§40, Step 3)."""
    if not docs:
        return []
        
    query_terms = set(query.lower().split())
    
    for doc in docs:
        content_terms = doc.content.lower().split()
        # Density: how much of the query is found in the doc content
        matches = sum(1 for qt in query_terms if qt in content_terms)
        density = matches / max(1, len(query_terms))
        
        # Bonus if title matches
        if any(qt in doc.title.lower() for qt in query_terms):
            density += 0.2
            
        doc.score = doc.score + density # combine RRF with rerank score

    return sorted(docs, key=lambda d: d.score, reverse=True)


# ══════════════════════════════════════════════════════════════════════════
# 4. Corrective Loop (Grading)
# ══════════════════════════════════════════════════════════════════════════

def grade_context_relevance(query: str, docs: list[RetrievedDocument]) -> RelevanceGrade:
    """Grade retrieved context against the query (§40, Step 5).
    
    If evidence is weak, explicitly abstain.
    """
    if not docs:
        return RelevanceGrade(
            is_relevant=False,
            confidence=RetrievalConfidence.INSUFFICIENT,
            reason="No documents were retrieved.",
            missing_knowledge=query,
        )

    # In a deterministic mock, we use the highest rerank score to grade confidence
    best_score = docs[0].score
    
    # Thresholds (calibrated to the mock scoring)
    if best_score > 0.4:
        return RelevanceGrade(
            is_relevant=True,
            confidence=RetrievalConfidence.HIGH,
            reason="Strong semantic and exact-term matches found.",
        )
    elif best_score > 0.1:
        return RelevanceGrade(
            is_relevant=True,
            confidence=RetrievalConfidence.MEDIUM,
            reason="Partial matches found, evidence may be broad.",
        )
    else:
        return RelevanceGrade(
            is_relevant=False,
            confidence=RetrievalConfidence.INSUFFICIENT,
            reason="Retrieved documents have negligible overlap with the query.",
            missing_knowledge=query,
        )


# ══════════════════════════════════════════════════════════════════════════
# 5. Graph Lookup
# ══════════════════════════════════════════════════════════════════════════

def graph_lookup(node_id: str) -> list[str]:
    """Multi-hop relationship lookup for vendor/style adjacencies (§39)."""
    return RELATIONSHIP_GRAPH.get(node_id, [])
