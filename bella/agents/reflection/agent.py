"""Reflection Agent (§50).

Analyzes completed sessions to propose prompt improvements.
Cannot set prompts to active natively; creates PROPOSED versions only.
"""

from typing import List

from pydantic import Field

from bella.agents.base import Agent, StateSlice, Tool, ToolResult, ToolStatus, ToolMetadata, ParameterSchema
from bella.memory.models import PromptVersion, PromptVersionStatus


class CritiquePromptTool(Tool):
    """Critique an active prompt against a conversation transcript."""
    
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="critique_prompt",
            description="Analyzes a prompt's effectiveness based on the transcript.",
            parameters=[
                ParameterSchema(name="agent_name", type="str", description="Name of the agent"),
                ParameterSchema(name="transcript", type="str", description="Conversation transcript")
            ]
        )
    
    async def execute(self, **kwargs) -> ToolResult:
        agent_name = kwargs.get("agent_name")
        transcript = kwargs.get("transcript")
        
        if not agent_name or not transcript:
            return ToolResult(tool_name="critique_prompt", status=ToolStatus.ERROR, error_message="Missing agent_name or transcript")
            
        # In a real system, this would invoke the LLM to write a critique
        critique = f"Critique for {agent_name}: Prompt failed to enforce budget constraints in turn 3."
        
        return ToolResult(tool_name="critique_prompt", status=ToolStatus.SUCCESS, data={"critique": critique})


class ProposePromptRevisionTool(Tool):
    """Propose a new prompt version for an agent."""
    
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="propose_prompt_revision",
            description="Writes a proposed prompt version to the repository.",
            parameters=[
                ParameterSchema(name="agent_name", type="str", description="Name of the agent"),
                ParameterSchema(name="new_prompt_text", type="str", description="The new prompt content"),
                ParameterSchema(name="rationale", type="str", description="Why this change is needed")
            ]
        )
    
    async def execute(self, **kwargs) -> ToolResult:
        agent_name = kwargs.get("agent_name")
        new_prompt_text = kwargs.get("new_prompt_text")
        rationale = kwargs.get("rationale")
        
        if not agent_name or not new_prompt_text:
            return ToolResult(tool_name="propose_prompt_revision", status=ToolStatus.ERROR, error_message="Missing required fields.")
            
        # The key constraint: it only creates PROPOSED versions
        proposed = PromptVersion(
            agent_owner=agent_name,
            version_number=1,
            content_ref="file:///tmp/new_prompt.txt", # mock path
            rationale=rationale or "auto",
            status=PromptVersionStatus.PROPOSED
        )
        
        # Here we would normally save to PromptVersionRepository
        # We'll return the serialized version
        return ToolResult(tool_name="propose_prompt_revision", status=ToolStatus.SUCCESS, data=proposed.model_dump(mode="json"))


class RequestEvalGateCheckTool(Tool):
    """Trigger the Evaluation Harness for a proposed prompt."""
    
    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name="request_eval_gate_check",
            description="Requests eval scoring for a proposed prompt version.",
            parameters=[
                ParameterSchema(name="prompt_version_id", type="str", description="ID of the prompt version")
            ]
        )
    
    async def execute(self, **kwargs) -> ToolResult:
        prompt_version_id = kwargs.get("prompt_version_id")
        
        if not prompt_version_id:
            return ToolResult(tool_name="request_eval_gate_check", status=ToolStatus.ERROR, error_message="Missing prompt_version_id")
            
        # Normally this triggers an async job or calls the harness directly
        # Returns acknowledgment
        return ToolResult(tool_name="request_eval_gate_check", status=ToolStatus.SUCCESS, data={"status": f"Eval check requested for {prompt_version_id}"})


class ReflectionAgent(Agent):
    """Agent that analyzes transcripts and proposes prompt improvements (§50)."""

    @property
    def name(self) -> str:
        return "reflection_agent"

    @property
    def responsibility(self) -> str:
        return "Critiques active prompts and proposes prompt improvements based on conversation history."

    @property
    def allowed_tools(self) -> List[str]:
        return [
            "load_transcript", 
            "critique_prompt", 
            "propose_prompt_revision", 
            "request_eval_gate_check"
        ]

    @property
    def state_slice(self) -> StateSlice:
        # Reads transcript (which is not in ConversationState directly, but managed by turn_repo)
        # Writes NO conversation state. Only writes PromptVersions.
        return StateSlice(reads=frozenset(), writes=frozenset())
        
    def get_tools(self) -> List[Tool]:
        return [
            CritiquePromptTool(),
            ProposePromptRevisionTool(),
            RequestEvalGateCheckTool(),
        ]
