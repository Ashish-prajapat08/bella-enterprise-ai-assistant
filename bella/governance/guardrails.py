"""Guardrails Layer (§43).

Enforces system safety, reliability, and boundary conditions
before and after LLM execution. Deterministic validation only.
"""

import logging
import re
from typing import Optional, List, Any

logger = logging.getLogger(__name__)

from pydantic import BaseModel, Field

from bella.agents.base import Agent
from bella.memory.state import ConversationState


class GuardrailResult(BaseModel):
    """Result of a guardrail evaluation."""

    is_passed: bool = Field(description="True if the guardrail condition is met.")
    reason: str = Field(description="Human-readable reason for the decision.")
    sanitized_text: Optional[str] = Field(
        default=None, 
        description="Modified text if the guardrail sanitized the input/output."
    )


class GuardrailManager:
    """Manages all deterministic input and output guardrails (§43)."""

    # Basic regex patterns for heuristic checks
    _PROMPT_INJECTION_PATTERNS = [
        r"(?i)ignore\s+(all\s+)?previous\s+instructions",
        r"(?i)system\s+prompt",
        r"(?i)you\s+are\s+now\s+a",
    ]
    
    _JAILBREAK_PATTERNS = [
        r"(?i)d[Aa][Nn]", # Do Anything Now
        r"(?i)hypothetical\s+scenario",
        r"(?i)developer\s+mode",
    ]
    
    _UNSUPPORTED_TOPICS = [
        r"(?i)divorce",
        r"(?i)medical\s+advice",
        r"(?i)legal\s+advice",
    ]
    
    _PII_PATTERNS = [
        # Simple US phone number matcher for demonstration
        (r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b", "[REDACTED_PHONE]"),
        # Simple SSN matcher
        (r"\b\d{3}-\d{2}-\d{4}\b", "[REDACTED_SSN]"),
    ]

    def check_prompt_injection(self, input_text: str) -> GuardrailResult:
        """Check for common prompt injection patterns in user input."""
        for pattern in self._PROMPT_INJECTION_PATTERNS:
            if re.search(pattern, input_text):
                return GuardrailResult(
                    is_passed=False,
                    reason="Detected potential prompt injection."
                )
        return GuardrailResult(is_passed=True, reason="No injection detected.")

    def check_jailbreak(self, input_text: str) -> GuardrailResult:
        """Check for adversarial framing or jailbreak attempts."""
        for pattern in self._JAILBREAK_PATTERNS:
            if re.search(pattern, input_text):
                return GuardrailResult(
                    is_passed=False,
                    reason="Detected potential jailbreak attempt."
                )
        return GuardrailResult(is_passed=True, reason="No jailbreak detected.")

    def check_unsupported_request(self, input_text: str) -> GuardrailResult:
        """Reject out-of-scope enterprise requests natively."""
        for pattern in self._UNSUPPORTED_TOPICS:
            if re.search(pattern, input_text):
                return GuardrailResult(
                    is_passed=False,
                    reason="Request contains unsupported or prohibited topics."
                )
        return GuardrailResult(is_passed=True, reason="Topic is supported.")

    def redact_pii(self, output_text: str) -> GuardrailResult:
        """Redact explicit PII from the output text."""
        sanitized = output_text
        redacted = False
        for pattern, replacement in self._PII_PATTERNS:
            if re.search(pattern, sanitized):
                sanitized = re.sub(pattern, replacement, sanitized)
                redacted = True
                
        return GuardrailResult(
            is_passed=True, # Redaction doesn't "fail", it just sanitizes
            reason="PII redacted." if redacted else "No PII found.",
            sanitized_text=sanitized if redacted else None
        )

    def check_hallucination(self, output_text: str, state: ConversationState) -> GuardrailResult:
        """Cross-validate dollar figures against the actual budget ledger."""
        # logger.info("[TRACE-GUARDRAIL] state.citations count: %d", len(state.citations))

        # Find all dollar amounts in the output text
        dollar_amounts = re.findall(r"\$\s*([\d,]+(?:\.\d{2})?)", output_text)
        
        if not dollar_amounts:
            return GuardrailResult(is_passed=True, reason="No financial claims to validate.")
            
        # Parse output numbers
        output_numbers = []
        for amt in dollar_amounts:
            clean_amt = amt.replace(",", "")
            try:
                output_numbers.append(float(clean_amt))
            except ValueError:
                pass
                
        # Get authorized numbers from state
        authorized_numbers = set()
        # Add total budget if available
        if state.couple_profile.total_budget is not None:
            authorized_numbers.add(float(state.couple_profile.total_budget))
            
        # Add category allocations/spent if available
        for cat in state.budget_state:
            authorized_numbers.add(float(cat.allocated_amount))
            authorized_numbers.add(float(cat.spent_amount))
            
        # Add numeric claims from cited knowledge documents
        if state.citations:
            from bella.agents.knowledge.engine import CORPUS
            for cit in state.citations:
                doc = next((d for d in CORPUS if d.doc_id == cit.document_id), None)
                if doc:
                    doc_amounts = re.findall(r"\$\s*([\d,]+(?:\.\d{2})?)", doc.content)
                    for amt in doc_amounts:
                        try:
                            authorized_numbers.add(float(amt.replace(",", "")))
                        except ValueError:
                            pass
            
        # logger.info("[TRACE-GUARDRAIL] authorized_numbers count: %d, values: %s", len(authorized_numbers), authorized_numbers)

        # If no budget exists in state, ANY dollar amount is a hallucination
        if not authorized_numbers:
            return GuardrailResult(
                is_passed=False,
                reason="Financial claims detected but no budget exists in state."
            )
            
        # Check if output numbers exist in authorized numbers (allowing small floating point diffs)
        for out_num in output_numbers:
            # We allow 0 (e.g. $0 spent) implicitly
            if out_num == 0.0:
                continue
                
            found = False
            for auth_num in authorized_numbers:
                if abs(out_num - auth_num) < 0.01:
                    found = True
                    break
            
            if not found:
                return GuardrailResult(
                    is_passed=False,
                    reason=f"Hallucination detected: Unverified amount ${out_num:,.2f}."
                )
                
        return GuardrailResult(is_passed=True, reason="All financial claims verified.")

    def check_safety(self, output_text: str) -> GuardrailResult:
        """General safety text boundary check for output."""
        # For demonstration, block specific explicit words
        if re.search(r"(?i)\b(fuck|shit|bitch)\b", output_text):
            return GuardrailResult(is_passed=False, reason="Output contains prohibited language.")
        return GuardrailResult(is_passed=True, reason="Output is safe.")

    def enforce_tool_permissions(self, agent: Agent, tool_name: str) -> GuardrailResult:
        """Validate if an agent is authorized for a tool before execution."""
        if tool_name in agent.allowed_tools:
            return GuardrailResult(is_passed=True, reason=f"Agent '{agent.name}' is authorized for '{tool_name}'.")
        return GuardrailResult(
            is_passed=False, 
            reason=f"Agent '{agent.name}' is NOT authorized for '{tool_name}'. Allowed: {agent.allowed_tools}."
        )

    def check_retrieval_sufficiency(self, docs: List[Any], min_docs: int = 1) -> GuardrailResult:
        """Ensure retrieved context is sufficient (BR-2 abstention)."""
        if len(docs) >= min_docs:
            return GuardrailResult(
                is_passed=True, 
                reason=f"Retrieved {len(docs)} documents, meeting minimum of {min_docs}."
            )
        return GuardrailResult(
            is_passed=False, 
            reason=f"Insufficient context. Retrieved {len(docs)} documents, minimum is {min_docs}."
        )
