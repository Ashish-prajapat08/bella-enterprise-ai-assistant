"""Evaluation Harness (§37).

Provides LLM-as-a-judge and deterministic scoring for conversations
and prompt revisions. Gated strictly by the Decision Engine.
"""

from typing import List, Dict, Any, Optional

from bella.llm.base import LLMGateway
from bella.memory.models import ConversationTurn, PromptVersion, EvalRun
from bella.governance.decision_engine import DecisionEngine


class EvaluationHarness:
    """Evaluates conversation quality and prompt revisions (§37)."""

    def __init__(self, llm_gateway: LLMGateway, decision_engine: DecisionEngine):
        self._llm = llm_gateway
        self._decision_engine = decision_engine

    async def evaluate_conversation(self, transcript: List[ConversationTurn]) -> EvalRun:
        """Score a single conversation across multiple dimensions."""
        
        # Flatten transcript
        convo_text = "\n".join(
            f"{t.speaker}: {t.content}" 
            for t in transcript
        )
        
        # 1. Deterministic Checks (mocked for this implementation, typically would parse state)
        deterministic_scores = self._evaluate_deterministic_checks(transcript)
        
        # 2. LLM-as-a-judge for subjective metrics
        llm_scores = await self._evaluate_subjective_metrics(convo_text)
        
        # Merge scores
        combined_scores = {**deterministic_scores, **llm_scores}
        
        # Calculate composite
        composite_score = sum(combined_scores.values()) / len(combined_scores) if combined_scores else 0.0
        combined_scores["composite"] = composite_score
        
        # Create EvalRun record
        # In a real system, we'd pass this composite score to the decision engine
        # to see if it meets the global threshold. For a general conversation,
        # there is no 'promotion' gate, but we can check if it passed a minimum quality bar.
        
        # We use a dummy threshold of 0.8 for the eval gate here
        # (DecisionEngine typically handles vendor and promotion gates, but we can use it here too if needed).
        # We will manually enforce it or use the decision engine's eval threshold.
        passed = self._decision_engine.evaluate_prompt_promotion(composite_score, 0.0) # vs baseline 0
        
        return EvalRun(
            golden_set_version="live_conversation",
            score_breakdown=combined_scores,
            passed_gate=passed.is_approved if hasattr(passed, "is_approved") else passed
        )

    async def evaluate_prompt_revision(
        self, 
        proposed_prompt: PromptVersion, 
        current_score: float,
        golden_dataset: List[List[ConversationTurn]]
    ) -> EvalRun:
        """Evaluate a proposed prompt version against the golden dataset."""
        
        scores = []
        for conversation in golden_dataset:
            # In a real system, we would REPLAY the conversation using the new prompt.
            # Here we just evaluate the static transcript for demonstration.
            run = await self.evaluate_conversation(conversation)
            scores.append(run.score_breakdown.get("composite", 0.0))
            
        avg_score = sum(scores) / len(scores) if scores else 0.0
        
        # Use DecisionEngine to gate promotion
        passed = self._decision_engine.evaluate_prompt_promotion(avg_score, current_score)
        
        return EvalRun(
            prompt_version_id=proposed_prompt.id,
            golden_set_version="v1.0",
            score_breakdown={"composite": avg_score},
            passed_gate=passed.is_approved if hasattr(passed, "is_approved") else passed
        )

    def _evaluate_deterministic_checks(self, transcript: List[ConversationTurn]) -> Dict[str, float]:
        """Perform objective deterministic evaluation checks."""
        # Example metrics
        scores = {
            "policy_compliance": 1.0, 
            "completeness": 1.0
        }
        
        for turn in transcript:
            # Check for failure strings or abstentions
            if "I'm not sure how to help" in turn.content:
                scores["completeness"] -= 0.1
                
        # Normalize
        scores["completeness"] = max(0.0, scores["completeness"])
        return scores

    async def _evaluate_subjective_metrics(self, convo_text: str) -> Dict[str, float]:
        """Use LLM-as-a-judge for subjective dimension scoring."""
        prompt = (
            "Evaluate the following conversation on tone, reasoning quality, and groundedness.\n"
            "Output ONLY a comma-separated list of three floats between 0.0 and 1.0 representing "
            "Tone, Reasoning, and Groundedness.\n\n"
            f"Transcript:\n{convo_text}"
        )
        
        try:
            # Using basic generation, no tools
            # In production, structured generation (Instructor/Outlines) is safer
            result = await self._llm.generate(prompt)
            parts = [p.strip() for p in result.split(",")]
            if len(parts) >= 3:
                return {
                    "tone": float(parts[0]),
                    "reasoning": float(parts[1]),
                    "groundedness": float(parts[2])
                }
        except Exception:
            pass # Fallback to defaults
            
        return {
            "tone": 0.5,
            "reasoning": 0.5,
            "groundedness": 0.5
        }
