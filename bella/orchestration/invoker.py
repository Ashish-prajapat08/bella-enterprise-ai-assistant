# import json
# from typing import Any

# from bella.agents.base import Agent, ToolRequest
# from bella.memory.state import ConversationState
# from bella.orchestration.models import PlanStep

# async def production_agent_invoker(agent: Agent, step: PlanStep, state: ConversationState) -> str:
#     """Production AgentInvoker that executes tools deterministically without an LLM."""
    
#     tool_name = step.parameters.get("action")
#     tools = getattr(agent, "_tools", [])
    
#     if not tools:
#         return f"Agent {agent.name} has no tools available."
        
#     # Find the correct tool
#     tool = next((t for t in tools if t.name == tool_name), None)
#     if not tool:
#         if tool_name:
#             return f"Agent {agent.name} does not have a tool named '{tool_name}'."
#         # Fallback to the first tool if action is not explicitly provided
#         tool = tools[0]
        
#     # Build ToolRequest (injecting state per tool contract)
#     req_params = dict(step.parameters)
#     req_params["state"] = state
#     request = ToolRequest(
#         tool_name=tool.name,
#         parameters=req_params,
#         session_id=state.session_id,
#     )
    
#     # Execute the selected tool
#     try:
#         result = await tool.execute(request)
#     except Exception as e:
#         return f"Agent {agent.name} encountered an error while executing {tool.name}: {str(e)}"
        
#     # Return a natural-language response generated from the ToolResult
#     if result.status.value == "success":
#         data_str = json.dumps(result.data, indent=2) if result.data else "Task completed successfully."
#         return f"Agent {agent.name} successfully executed {tool.name}:\n{data_str}"
#     else:
#         return f"Agent {agent.name} failed to execute {tool.name}:\nError: {result.error_message}"
