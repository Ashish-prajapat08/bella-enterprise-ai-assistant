import asyncio
from bella.config import BellaConfig
from bella.container import Container
from bella.orchestration.intent import LLMIntentClassifier, FakeIntentClassifier

def main():
    # 1. Testing Flow
    test_container = Container.for_testing()
    test_workflow = test_container.workflow_engine
    test_planner = test_workflow._planner
    print(f"TESTING PLANNER INTENT CLASSIFIER: {type(test_planner._classifier).__name__}")

    # 2. Production Flow
    import os
    os.environ["OPENAI_API_KEY"] = "dummy"
    config = BellaConfig()
    prod_container = Container(config)
    prod_container.init_db()
    prod_container.init_llm()
    prod_workflow = prod_container.workflow_engine
    prod_planner = prod_workflow._planner
    print(f"PRODUCTION PLANNER INTENT CLASSIFIER: {type(prod_planner._classifier).__name__}")

if __name__ == "__main__":
    main()
