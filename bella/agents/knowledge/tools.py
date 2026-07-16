"""Knowledge Agent tools (§49).

1. `retrieve_hybrid`: Runs dense+sparse retrieval with RRF.
2. `rerank_candidates`: Rescores the candidate set for precision.
3. `graph_lookup`: Vendor/style relationship traversal.
4. `grade_context_relevance`: Corrective loop to explicitly catch hallucinations.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

from bella.agents.base import (
    ParameterSchema,
    Tool,
    ToolMetadata,
    ToolRequest,
    ToolResult,
    ToolStatus,
)
from bella.agents.knowledge.engine import (
    grade_context_relevance,
    graph_lookup,
    rerank_candidates,
    retrieve_hybrid,
)
from bella.agents.knowledge.models import RetrievedDocument, RelevanceGrade
from bella.llm.base import LLMGateway
from bella.llm.models import LLMRequest, LLMMessage, MessageRole


class RetrieveHybridTool(Tool):
    """Hybrid retrieval tool using RRF."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="retrieve_hybrid",
            description="Retrieve knowledge documents using dense and sparse search.",
            parameters=[
                ParameterSchema(
                    name="query",
                    type="str",
                    description="The search query.",
                ),
                ParameterSchema(
                    name="top_k",
                    type="int",
                    description="Number of documents to retrieve.",
                    required=False,
                ),
            ],
            reads_state=["todo_state"],  # To infer planning stage (US-4)
            writes_state=[],  # Returns data to the agent
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        query = request.parameters.get("query")
        top_k = request.parameters.get("top_k", 3)
        
        if not query:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'query'",
            )

        docs = retrieve_hybrid(query, top_k)
        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={"documents": [d.model_dump() for d in docs]},
        )


class RerankCandidatesTool(Tool):
    """Re-rank candidates for precision."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="rerank_candidates",
            description="Re-rank retrieved candidates to improve precision.",
            parameters=[
                ParameterSchema(
                    name="query",
                    type="str",
                    description="The original search query.",
                ),
                ParameterSchema(
                    name="documents",
                    type="list[dict]",
                    description="The list of document dictionaries to rerank.",
                ),
            ],
            reads_state=[],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        query = request.parameters.get("query")
        raw_docs = request.parameters.get("documents", [])
        
        if not query:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'query'",
            )

        docs = [RetrievedDocument(**d) for d in raw_docs]
        reranked = rerank_candidates(query, docs)
        
        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={"documents": [d.model_dump() for d in reranked]},
        )


class GradeContextRelevanceTool(Tool):
    """Corrective loop constraint (abstention logic)."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="grade_context_relevance",
            description="Grade the retrieved context against the query to prevent hallucination.",
            parameters=[
                ParameterSchema(
                    name="query",
                    type="str",
                    description="The original search query.",
                ),
                ParameterSchema(
                    name="documents",
                    type="list[dict]",
                    description="The final list of reranked documents.",
                ),
            ],
            reads_state=[],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        query = request.parameters.get("query")
        raw_docs = request.parameters.get("documents", [])
        
        if not query:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'query'",
            )

        docs = [RetrievedDocument(**d) for d in raw_docs]
        grade = grade_context_relevance(query, docs)
        
        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data=grade.model_dump(),
        )


class GraphLookupTool(Tool):
    """Vendor and style adjacency graph lookup."""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="graph_lookup",
            description="Look up adjacent concepts/vendors in the knowledge graph.",
            parameters=[
                ParameterSchema(
                    name="node_id",
                    type="str",
                    description="The ID of the graph node (e.g., 'style:rustic').",
                ),
            ],
            reads_state=[],
            writes_state=[],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        node_id = request.parameters.get("node_id")
        
        if not node_id:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'node_id'",
            )

        neighbors = graph_lookup(node_id)
        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={"adjacent_nodes": neighbors},
        )


class SynthesizeKnowledgeTool(Tool):
    """Conversational RAG Synthesis tool that orchestrates the entire pipeline."""

    def __init__(self, llm_gateway: LLMGateway) -> None:
        self._llm_gateway = llm_gateway

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="synthesize_knowledge",
            description="Retrieve, grade, and synthesize an answer to the user's question.",
            parameters=[
                ParameterSchema(
                    name="topic",
                    type="str",
                    description="The topic or question to search for.",
                    required=False,
                ),
                ParameterSchema(
                    name="question",
                    type="str",
                    description="The topic or question to search for.",
                    required=False,
                ),
            ],
            reads_state=["todo_state"],
            writes_state=["citations"],
        )

    async def execute(self, request: ToolRequest) -> ToolResult:
        query = request.parameters.get("topic") or request.parameters.get("question")
        
        if not query:
            return ToolResult(
                tool_name=self.name,
                status=ToolStatus.VALIDATION_ERROR,
                error_message="Missing required parameter: 'topic' or 'question'",
            )

        # 1. Retrieve
        docs = retrieve_hybrid(query, top_k=3)
        
        # 2. Rerank
        reranked_docs = rerank_candidates(query, docs)
        
        # 3. Grade
        grade = grade_context_relevance(query, reranked_docs)
        
        # 4. Synthesize
        if not grade.is_relevant:
            answer = (
                "I couldn't find specific information on that in my knowledge base. "
                "Would you like me to suggest related topics or connect you with a vendor?"
            )
        else:
            # Build context string
            context_parts = []
            for d in reranked_docs:
                context_parts.append(f"Title: {d.title}\nContent: {d.content}")
            context_str = "\n\n".join(context_parts)
            
            prompt = (
                f"You are a helpful wedding planning assistant.\n"
                f"Answer the user's question using ONLY the provided context.\n"
                f"If the context does not contain the answer, say you don't know.\n\n"
                f"Context:\n{context_str}\n\n"
                f"Question: {query}"
            )
            
            llm_request = LLMRequest(
                messages=[LLMMessage(role=MessageRole.USER, content=prompt)],
            )
            llm_response = await self._llm_gateway.complete(llm_request)
            answer = llm_response.content

        # 5. Populate ConversationState citations
        state = request.parameters.get("state")
        if state is not None:
            from bella.memory.models import Citation
            state.citations.clear()
            for doc in reranked_docs:
                state.citations.append(
                    Citation(
                        document_id=doc.doc_id,
                        title=doc.title,
                        relevance_score=doc.score
                    )
                )

        # logger.info("[TRACE-KNOWLEDGE] reranked_docs count: %d", len(reranked_docs))
        _state_for_log = request.parameters.get("state")
        # logger.info("[TRACE-KNOWLEDGE] state.citations count before return: %d", len(_state_for_log.citations) if _state_for_log else -1)

        return ToolResult(
            tool_name=self.name,
            status=ToolStatus.SUCCESS,
            data={
                "synthesized_answer": answer,
                "documents": [d.model_dump() for d in reranked_docs],
                "grade": grade.confidence.value,
            },
        )
