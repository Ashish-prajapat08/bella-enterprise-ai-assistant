#!/usr/bin/env python3
"""Unit tests for the Knowledge Agent — Module 9 (§49, §40).

All tests are zero-network, deterministic.
Tests use direct function calls to engine.py and tool.execute().

Test coverage:
- Query transformation
- Hybrid retrieval (Sparse + Dense mock)
- RRF math
- Re-ranking cross-encoder mock
- Corrective loop / evidence grading (Abstention boundary)
- Graph lookup
- Tool executions and validation
- KnowledgeAgent interface and registry
"""
import sys
import os
import asyncio

os.chdir("/Users/ashish/Desktop/dotkonnekt")
sys.path.insert(0, "/Users/ashish/Desktop/dotkonnekt")

passed = 0
failed = 0
errors = []

def test(name):
    def decorator(func):
        func._test_name = name
        return func
    return decorator

async def run_tests(test_funcs):
    global passed, failed
    for func in test_funcs:
        name = getattr(func, '_test_name', func.__name__)
        try:
            if asyncio.iscoroutinefunction(func):
                await func()
            else:
                func()
            passed += 1
            print(f"  PASSED  {name}")
        except Exception as e:
            failed += 1
            import traceback
            tb = traceback.format_exc()
            errors.append((name, f"{e}\n{tb}"))
            print(f"  FAILED  {name}: {e}")


# ── Imports ──────────────────────────────────────────────────────────
from bella.agents.base import Agent, ToolRequest, ToolStatus
from bella.agents.registry import ToolRegistry
from bella.memory.state import ConversationState

from bella.agents.knowledge.models import (
    RetrievedDocument, RetrievalConfidence, RelevanceGrade,
)
from bella.agents.knowledge.engine import (
    decompose_query, _sparse_search, _dense_search,
    retrieve_hybrid, rerank_candidates, grade_context_relevance, graph_lookup
)
from bella.agents.knowledge.tools import (
    RetrieveHybridTool, RerankCandidatesTool,
    GradeContextRelevanceTool, GraphLookupTool
)
from bella.agents.knowledge.agent import KnowledgeAgent


# ══════════════════════════════════════════════════════════════════════
# Engine: RAG Pipeline Tests
# ══════════════════════════════════════════════════════════════════════

@test("Engine: Query Transformation")
def test_decompose_query():
    query = "what should I do now and what is a good rustic theme"
    parts = decompose_query(query)
    assert len(parts) == 2
    assert "what should I do now" in parts
    assert "what is a good rustic theme" in parts

@test("Engine: Sparse Search (BM25 mock)")
def test_sparse_search():
    res = _sparse_search("budget")
    assert len(res) > 0
    assert "budget" in [t.lower() for t in res[0].tags]

@test("Engine: Dense Search (Vector mock)")
def test_dense_search():
    # Tag intersection should pick it up even if word isn't strictly in content
    res = _dense_search("budget")
    assert len(res) > 0

@test("Engine: Hybrid RRF Retrieval")
def test_hybrid_rrf():
    # Should fuse results from sparse and dense
    res = retrieve_hybrid("budget and timeline", top_k=2)
    assert len(res) == 2
    # Ensure they have RRF scores (small floats)
    assert res[0].score > 0
    assert res[0].score < 1.0  # RRF scores are fractions

@test("Engine: Re-ranking")
def test_rerank():
    doc1 = RetrievedDocument(doc_id="1", title="A", content="this is a rustic test", url="u", score=0.1)
    doc2 = RetrievedDocument(doc_id="2", title="B", content="nothing relevant", url="u", score=0.2)
    
    # doc1 has exact match for "rustic", density will boost it above doc2
    res = rerank_candidates("rustic", [doc1, doc2])
    assert res[0].doc_id == "1"
    assert res[1].doc_id == "2"

@test("Engine: Grading (HIGH confidence)")
def test_grade_high():
    doc = RetrievedDocument(doc_id="1", title="A", content="A", url="u", score=0.6)
    grade = grade_context_relevance("test", [doc])
    assert grade.is_relevant
    assert grade.confidence == RetrievalConfidence.HIGH

@test("Engine: Grading (INSUFFICIENT confidence abstention)")
def test_grade_insufficient():
    doc = RetrievedDocument(doc_id="1", title="A", content="A", url="u", score=0.05)
    grade = grade_context_relevance("test", [doc])
    assert not grade.is_relevant
    assert grade.confidence == RetrievalConfidence.INSUFFICIENT

@test("Engine: Grading (Empty docs)")
def test_grade_empty():
    grade = grade_context_relevance("test", [])
    assert not grade.is_relevant
    assert grade.confidence == RetrievalConfidence.INSUFFICIENT

@test("Engine: Graph Lookup")
def test_graph_lookup():
    res = graph_lookup("style:rustic")
    assert "vendor:photographer:earthy_tones" in res


# ══════════════════════════════════════════════════════════════════════
# Tools Tests
# ══════════════════════════════════════════════════════════════════════

@test("Tool: retrieve_hybrid")
async def test_tool_retrieve():
    tool = RetrieveHybridTool()
    req = ToolRequest(tool_name="retrieve_hybrid", parameters={"query": "budget"})
    res = await tool.execute(req)
    assert res.status == ToolStatus.SUCCESS
    assert "documents" in res.data
    assert len(res.data["documents"]) > 0

@test("Tool: rerank_candidates")
async def test_tool_rerank():
    tool = RerankCandidatesTool()
    docs = [{"doc_id": "1", "title": "A", "content": "budget", "url": "x", "score": 0.1, "tags": []}]
    req = ToolRequest(tool_name="rerank_candidates", parameters={"query": "budget", "documents": docs})
    res = await tool.execute(req)
    assert res.status == ToolStatus.SUCCESS

@test("Tool: grade_context_relevance")
async def test_tool_grade():
    tool = GradeContextRelevanceTool()
    docs = [{"doc_id": "1", "title": "A", "content": "budget", "url": "x", "score": 0.9, "tags": []}]
    req = ToolRequest(tool_name="grade_context_relevance", parameters={"query": "budget", "documents": docs})
    res = await tool.execute(req)
    assert res.status == ToolStatus.SUCCESS
    assert res.data["is_relevant"] is True
    assert res.data["confidence"] == "high"

@test("Tool: graph_lookup")
async def test_tool_graph():
    tool = GraphLookupTool()
    req = ToolRequest(tool_name="graph_lookup", parameters={"node_id": "style:rustic"})
    res = await tool.execute(req)
    assert res.status == ToolStatus.SUCCESS
    assert len(res.data["adjacent_nodes"]) == 2


# ══════════════════════════════════════════════════════════════════════
# KnowledgeAgent Interface Tests
# ══════════════════════════════════════════════════════════════════════

@test("KnowledgeAgent: implements Agent")
def test_agent_interface():
    assert isinstance(KnowledgeAgent(), Agent)

@test("KnowledgeAgent: name is 'knowledge_agent'")
def test_agent_name():
    assert KnowledgeAgent().name == "knowledge_agent"

@test("KnowledgeAgent: has 4 tools")
def test_agent_tools():
    agent = KnowledgeAgent()
    assert set(agent.allowed_tools) == {
        "retrieve_hybrid", "rerank_candidates", 
        "grade_context_relevance", "graph_lookup"
    }

@test("KnowledgeAgent: state_slice reads todo_state")
def test_agent_reads():
    assert KnowledgeAgent().state_slice.reads == {"todo_state"}

@test("KnowledgeAgent: state_slice writes citations")
def test_agent_writes():
    assert KnowledgeAgent().state_slice.writes == {"citations"}

@test("Registry: register KnowledgeAgent and tools")
def test_registry():
    registry = ToolRegistry()
    agent = KnowledgeAgent()
    for tool in agent.tools:
        registry.register_tool(tool)
    registry.register_agent(agent)
    assert registry.tool_count == 4
    assert registry.is_authorized("knowledge_agent", "retrieve_hybrid")


# ══════════════════════════════════════════════════════════════════════
# Run all tests
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    test_funcs = [v for v in globals().values() if callable(v) and hasattr(v, '_test_name')]
    print(f"\nRunning {len(test_funcs)} Knowledge Agent tests...\n")
    asyncio.run(run_tests(test_funcs))
    print(f"\n{'='*70}")
    print(f"Results: {passed} passed, {failed} failed out of {passed+failed} tests")
    if errors:
        print(f"\nFailed tests:")
        for name, e in errors:
            print(f"  ✗ {name}:\n{e}")
    print(f"{'='*70}")
    sys.exit(0 if failed == 0 else 1)
