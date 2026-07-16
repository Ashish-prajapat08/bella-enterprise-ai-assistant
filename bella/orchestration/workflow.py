"""Workflow Engine — the execution substrate (§51).

Coordinates the Planner Agent, domain agents, Decision Engine, and Session Store.
Enforces StateSlice boundaries, dependency ordering, and checkpointing.
"""

import copy
import logging
from typing import Any, Callable, Coroutine, Dict, List, Optional

from bella.agents.base import Agent
from bella.governance.decision_engine import DecisionEngine
from bella.memory.session_store import SessionStore
from bella.memory.state import ConversationState
from bella.orchestration.models import ExecutionPlan, PlannerResult, PlanStep
from bella.orchestration.planner import PlannerAgent

logger = logging.getLogger(__name__)

# Type alias for a function that can invoke an agent.
# In the real system, this will be the LLM loop that binds the agent's tools.
# For testing and the current deterministic phase, it's injected.
AgentInvoker = Callable[[Agent, PlanStep, ConversationState], Coroutine[Any, Any, str]]


class StateBoundaryViolationError(Exception):
    """Raised when an agent mutates state outside its declared StateSlice (§44, §51)."""
    pass


class WorkflowEngine:
    """The execution substrate (§51)."""

    def __init__(
        self,
        session_store: SessionStore,
        decision_engine: DecisionEngine,
        planner: PlannerAgent,
        agents: List[Agent],
        agent_invoker: Optional[AgentInvoker] = None,
    ) -> None:
        """Initialize the Workflow Engine.

        Args:
            session_store: For loading/checkpointing state.
            decision_engine: For evaluating business rules.
            planner: The Planner Agent.
            agents: List of available domain agents.
            agent_invoker: Async function to invoke a specific agent. Used to
                abstract the LLM tool-calling loop (or mock it in tests).
        """
        self._store = session_store
        self._decision = decision_engine
        self._planner = planner
        self._agents = {a.name: a for a in agents}
        self._invoker = agent_invoker or self._default_mock_invoker

    async def _default_mock_invoker(self, agent: Agent, step: PlanStep, state: ConversationState) -> str:
        """A default mock invoker that just records the invocation."""
        logger.info(f"Invoked {agent.name} with parameters {step.parameters}")
        return f"{agent.name} executed successfully."

    async def execute_turn(self, session_id: str, request_text: str) -> tuple[str, ConversationState]:
        """Execute a single conversation turn (§51).

        1. Load state.
        2. Plan (via PlannerAgent).
        3. Execute plan (dependency order, checkpointing, state slice enforcement).
        4. Return aggregated response and final in-memory state.
        """
        # 1. Load state
        state = await self._store.load_conversation_state(session_id)
        if not state:
            # For simplicity, if session doesn't exist, we create a blank one here or fail.
            # In production, SessionStore should probably create it.
            state = ConversationState(session_id=session_id)
        
        # 2. Planning
        try:
            planner_result = await self._planner.plan(request_text, state)
        except Exception as e:
            logger.error(f"[WorkflowEngine] Planner failed: {e}", exc_info=True)
            return "I encountered an error trying to understand your request. Please try again.", state

        # Handle non-plan outcomes (Clarification, OOS, Greetings)
        if planner_result.needs_clarification:
            await self._checkpoint_turn(state, planner_result)
            return planner_result.clarification_question or "", state

        if planner_result.is_direct_response:
            await self._checkpoint_turn(state, planner_result)
            return planner_result.direct_response or "", state

        if not planner_result.has_plan or not planner_result.plan:
            return "I'm not sure how to help with that.", state

        # 3. Execution
        plan = planner_result.plan
        
        # Log the dispatched agents (state write allowed by Planner's slice)
        state.agents_dispatched = plan.agent_names
        await self._store.save_conversation_state(state) # Checkpoint after planning
        
        responses = []
        # Sort steps by dependency (Kahn's algorithm for DAG)
        sorted_steps = self._topological_sort(plan.steps)
        
        for step in sorted_steps:
            if step.agent_name == "planner":
                logger.info(f"[WorkflowEngine] Handling profile update: {step.parameters}")
                params = step.parameters
                confirmations: list[str] = []

                if "location" in params:
                    state.couple_profile.location = params["location"]
                    confirmations.append(f"wedding location as {params['location']}")

                if "wedding_date" in params:
                    from dateutil import parser
                    raw_date = params["wedding_date"]
                    try:
                        parsed_datetime = parser.parse(str(raw_date))
                        parsed_date = parsed_datetime.date()
                        state.couple_profile.wedding_date = parsed_date
                        confirmations.append(
                            f"wedding date as {parsed_date.strftime('%B %d, %Y')}"
                        )
                    except (ValueError, TypeError, OverflowError):
                        pass

                budget_val = params.get("total_budget") or params.get("budget_amount")
                if budget_val:
                    from bella.orchestration.parameter_mapper import _normalize_currency
                    normalized = _normalize_currency(budget_val)
                    state.couple_profile.total_budget = normalized
                    confirmations.append(f"total budget as ₹{normalized:,.0f}")

                if params.get("action") == "view":
                    info = params.get("requested_info")
                    if info == "wedding_date":
                        date = state.couple_profile.wedding_date
                        if date:
                            responses.append(f"Your wedding is on {date.strftime('%B %d, %Y')}.")
                        else:
                            responses.append("You haven't told me your wedding date yet.")
                    elif info == "location":
                        loc = state.couple_profile.location
                        if loc:
                            responses.append(f"Your wedding is in {loc}.")
                        else:
                            responses.append("You haven't told me your wedding location yet.")
                    elif info == "style":
                        style = state.couple_profile.style_profile.aesthetic_tags
                        if style:
                            responses.append(f"Your wedding style is {', '.join(style)}.")
                        else:
                            responses.append("No style exists.")
                    continue

                if "style" in params:
                    state.couple_profile.style_profile.aesthetic_tags.append(params["style"])
                    confirmations.append(f"wedding style as {params['style']}")

                await self._store.save_conversation_state(state)

                if confirmations:
                    saved_str = ", ".join(confirmations)
                    responses.append(f"Got it! I've saved your {saved_str}.")

                continue

            agent = self._agents.get(step.agent_name)
            if not agent:
                logger.error(f"[WorkflowEngine] Agent {step.agent_name} not found.")
                continue
                
            # Deep copy state to enforce boundary
            pre_state_dict = state.model_dump()
            working_state = state.model_copy(deep=True)
            
            # Invoke Agent
            try:
                response_text = await self._invoker(agent, step, working_state)
                responses.append(response_text)
            except Exception as e:
                logger.error(f"[WorkflowEngine] Agent {agent.name} failed: {e}", exc_info=True)
                responses.append(f"Could not complete {agent.name} task.")
                continue # Mid-turn failure shouldn't kill the whole session (§34)

            # logger.info("[TRACE-WORKFLOW] after invoker: working_state.citations count: %d", len(working_state.citations))

            # Enforce StateSlice boundaries (§44, §51)
            self._enforce_state_slice(agent, pre_state_dict, working_state)
            
            # Checkpoint the valid mutations
            await self._apply_and_checkpoint(state, working_state, agent)

            # logger.info("[TRACE-WORKFLOW] after checkpoint: main_state.citations count: %d", len(state.citations))
            
            # Optional: Here we could explicitly invoke DecisionEngine for specific
            # domain rules if they aren't handled inside the agent's tool execution.
            # (In our current design, tools handle some gates, but we inject
            # DecisionEngine to enforce global gates).

        # 4. Aggregation (Naively joining for now; in a real system, Planner might summarize)
        state.merged_reply_draft = "\n\n".join(responses)
        await self._checkpoint_turn(state, planner_result)
        
        return state.merged_reply_draft, state

    async def _checkpoint_turn(self, state: ConversationState, planner_result: PlannerResult) -> None:
        """Checkpoint the turn to the session store."""
        state.turn_count += 1
        await self._store.save_conversation_state(state)

    def _topological_sort(self, steps: List[PlanStep]) -> List[PlanStep]:
        """Sort PlanSteps based on their `depends_on` graph."""
        step_map = {step.step_id: step for step in steps}
        in_degree = {step.step_id: 0 for step in steps}
        adj = {step.step_id: [] for step in steps}
        
        for step in steps:
            for dep in step.depends_on:
                if dep in adj:
                    adj[dep].append(step.step_id)
                    in_degree[step.step_id] += 1
                    
        queue = [step_id for step_id, deg in in_degree.items() if deg == 0]
        sorted_ids = []
        
        while queue:
            curr = queue.pop(0)
            sorted_ids.append(curr)
            for neighbor in adj[curr]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)
                    
        return [step_map[sid] for sid in sorted_ids if sid in step_map]

    def _enforce_state_slice(
        self, 
        agent: Agent, 
        pre_state_dict: Dict[str, Any], 
        post_state: ConversationState
    ) -> None:
        """Verify that the agent only mutated fields in its declared writes_state (§51)."""
        post_state_dict = post_state.model_dump()
        
        # Compare all fields to find mutations
        mutated_fields = set()
        for key, pre_val in pre_state_dict.items():
            if key not in post_state_dict:
                continue
            if pre_val != post_state_dict[key]:
                mutated_fields.add(key)
                
        allowed_writes = agent.state_slice.writes
        illegal_writes = mutated_fields - allowed_writes
        
        if illegal_writes:
            msg = (
                f"Agent '{agent.name}' attempted to modify fields outside its "
                f"declared state_slice: {illegal_writes}. Allowed: {allowed_writes}."
            )
            logger.critical(f"[WorkflowEngine] STATE BOUNDARY VIOLATION: {msg}")
            raise StateBoundaryViolationError(msg)

    async def _apply_and_checkpoint(
        self, 
        main_state: ConversationState, 
        working_state: ConversationState, 
        agent: Agent
    ) -> None:
        """Apply valid mutations and checkpoint to the DB."""
        for key in agent.state_slice.writes:
            setattr(main_state, key, getattr(working_state, key))
            
        await self._store.save_conversation_state(main_state)
