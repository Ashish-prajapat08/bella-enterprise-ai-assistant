"""Decision Engine (§52).

Centralizes every threshold and gating rule in the system.
"what counts as good enough" is defined in exactly one place, not scattered.
No agent state mutations happen here. Only pure deterministic evaluation.
"""

import logging

from bella.config import BellaConfig
from bella.governance.models import (
    BudgetGateResult,
    EvalGateResult,
    VendorGateResult,
)

logger = logging.getLogger(__name__)


class DecisionEngine:
    """The governance layer for thresholds and gates (§52)."""

    def __init__(self, config: BellaConfig) -> None:
        """Initialize the Decision Engine via dependency injection.

        Args:
            config: The typed configuration containing threshold variables.
        """
        self._config = config
        
        # In a real implementation these might come from config.
        # We define them explicitly here to enforce the deterministic policy.
        self._vendor_confidence_floor = 0.60  # Require at least 60% match
        self._eval_threshold = self._config.eval_threshold

    def evaluate_budget_allocation(self, allocated: float, total: float) -> BudgetGateResult:
        """Evaluate if the budget allocations are safe (BR-1).

        Args:
            allocated: The sum of all allocated category amounts.
            total: The overall budget ceiling.

        Returns:
            BudgetGateResult detailing the decision.
        """
        is_overallocated = allocated > total
        is_approved = not is_overallocated

        if is_overallocated:
            reason = f"Allocated amount (${allocated:.2f}) exceeds total budget (${total:.2f})."
            logger.warning(f"[DecisionEngine] Budget BR-1 Violation: {reason}")
        else:
            reason = f"Allocated amount (${allocated:.2f}) is within total budget (${total:.2f})."
            logger.info(f"[DecisionEngine] Budget check passed: {reason}")

        return BudgetGateResult(
            is_approved=is_approved,
            is_overallocated=is_overallocated,
            allocated_amount=allocated,
            total_budget=total,
            reason=reason,
        )

    def evaluate_vendor_confidence(self, score: float) -> VendorGateResult:
        """Evaluate if a vendor score meets the minimum floor (Section 47).

        Args:
            score: The composite match score (0.0 to 1.0).

        Returns:
            VendorGateResult detailing the decision.
        """
        is_approved = score >= self._vendor_confidence_floor

        if is_approved:
            reason = f"Score ({score:.2f}) meets or exceeds the floor ({self._vendor_confidence_floor:.2f})."
            logger.info(f"[DecisionEngine] Vendor check passed: {reason}")
        else:
            reason = f"Score ({score:.2f}) is below the required floor ({self._vendor_confidence_floor:.2f})."
            logger.warning(f"[DecisionEngine] Vendor check failed: {reason}")

        return VendorGateResult(
            is_approved=is_approved,
            score=score,
            floor_required=self._vendor_confidence_floor,
            reason=reason,
        )

    def evaluate_prompt_promotion(self, new_score: float, current_score: float) -> EvalGateResult:
        """Evaluate if a proposed prompt version can be promoted to active (§50, §37).
        
        A tie is treated as a rejection to avoid churn without benefit.

        Args:
            new_score: The evaluation score of the proposed prompt.
            current_score: The evaluation score of the active prompt.

        Returns:
            EvalGateResult detailing the decision.
        """
        # Must be strictly greater than current score, AND must pass global minimum threshold
        passes_minimum = new_score >= self._eval_threshold
        is_better = new_score > current_score
        
        is_approved = passes_minimum and is_better

        if is_approved:
            reason = f"New score ({new_score:.2f}) is strictly better than current ({current_score:.2f}) and passes minimum ({self._eval_threshold:.2f})."
            logger.info(f"[DecisionEngine] Eval promotion passed: {reason}")
        elif not passes_minimum:
            reason = f"New score ({new_score:.2f}) fails to meet global minimum threshold ({self._eval_threshold:.2f})."
            logger.warning(f"[DecisionEngine] Eval promotion failed: {reason}")
        else:
            reason = f"New score ({new_score:.2f}) is not strictly better than current ({current_score:.2f})."
            logger.info(f"[DecisionEngine] Eval promotion rejected (no improvement): {reason}")

        return EvalGateResult(
            is_approved=is_approved,
            new_score=new_score,
            current_score=current_score,
            reason=reason,
        )
