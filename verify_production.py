# import asyncio
# from typing import Any
# import sqlite3

# from bella.container import Container
# from bella.config import BellaConfig
# from bella.memory.state import ConversationState
# from bella.orchestration.models import IntentClassification, UserIntent, ConversationStage
# from bella.orchestration.response_formatter import format_tool_result

# # Mock Intent Classifier to bypass OpenAI
# class VerificationIntentClassifier:
#     def __init__(self, expected_classifications):
#         self.expected = expected_classifications
#         self.call_count = 0

#     async def classify(self, user_message: str, state: ConversationState) -> IntentClassification:
#         res = self.expected[self.call_count]
#         self.call_count += 1
#         return res

# async def verify():
#     # 1. Setup
#     container = Container.for_testing()
    
#     # 2. Mock intent outputs in order of user request:
#     expected_intents = [
#         IntentClassification(intents=[UserIntent.PROFILE_UPDATE], extracted_entities={"total_budget": 2000000}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Set my wedding budget to 20 lakh"),
#         IntentClassification(intents=[UserIntent.BUDGET], extracted_entities={}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Show my budget summary"),
#         IntentClassification(intents=[UserIntent.BUDGET], extracted_entities={"category": "catering", "budget_amount": 600000}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Increase catering budget to 6 lakh"),
#         IntentClassification(intents=[UserIntent.BUDGET], extracted_entities={"category": "venue", "budget_amount": 1800000}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Set venue budget to 18 lakh"),
#         IntentClassification(intents=[UserIntent.BUDGET], extracted_entities={}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Check if I am over budget"),
#         IntentClassification(intents=[UserIntent.TIMELINE], extracted_entities={"todo_title": "book venue"}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Add milestone book venue"),
#         IntentClassification(intents=[UserIntent.TIMELINE], extracted_entities={"action": "list"}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Show my todo list"),
#         IntentClassification(intents=[UserIntent.TIMELINE], extracted_entities={"action": "health"}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="How is my wedding timeline?"),
#         IntentClassification(intents=[UserIntent.KNOWLEDGE], extracted_entities={"topic": "wedding checklist"}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Give me a wedding checklist"),
#         IntentClassification(intents=[UserIntent.BUDGET], extracted_entities={"total_budget": 2000000}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="How should I plan my wedding budget?"),
#         IntentClassification(intents=[UserIntent.VENDOR], extracted_entities={"vendor_category": "photography"}, conversation_stage=ConversationStage.EARLY_PLANNING, confidence=1.0, raw_user_message="Find photographers"),
#     ]
    
#     workflow = container.workflow_engine
#     workflow._planner._classifier = VerificationIntentClassifier(expected_intents)
    
#     queries = [
#         "Set my wedding budget to 20 lakh",
#         "Show my budget summary",
#         "Increase catering budget to 6 lakh",
#         "Set venue budget to 18 lakh",
#         "Check if I am over budget",
#         "Add milestone book venue",
#         "Show my todo list",
#         "How is my wedding timeline?",
#         "Give me a wedding checklist",
#         "How should I plan my wedding budget?",
#         "Find photographers"
#     ]
    
#     session = await container._session_store.create_session()
#     session_id = session.id
    
#     for query in queries:
#         print(f"\n======================================")
#         print(f"USER: {query}")
#         result = await workflow.execute_turn(session_id, query)
#         if isinstance(result, str):
#             print(f"[System]: {result}")
#         else:
#             for i, reply in enumerate(result.agent_replies):
#                 formatted = format_tool_result(reply.tool_name, reply.result)
#                 print(f"[{reply.tool_name}]:\n{formatted}")

# asyncio.run(verify())
