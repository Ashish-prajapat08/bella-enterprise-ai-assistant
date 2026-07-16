"""Application Bootstrap and CLI Entry Point (§27, FR-9).

Provides the single entry point for the Bella Enterprise application.
Initializes the system via Dependency Injection (Container) and delegates
to either the CLI (primary) or the FastAPI layer (secondary).

No business logic is defined here.
"""

import sys
import argparse
import asyncio
import logging

from typing import Optional

from bella.config import BellaConfig
from bella.container import Container

logger = logging.getLogger(__name__)


def setup_logging(config: BellaConfig) -> None:
    """Initialize structured logging based on config."""
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


async def run_cli(container: Container) -> None:
    """Run the interactive Command Line Interface.
    
    Communicates exclusively with the WorkflowEngine and SessionStore.
    """
    workflow = container.workflow_engine
    store = container.session_store
    
    print("\n" + "="*50)
    print("💍 Welcome to Bella: Enterprise Wedding Planner")
    print("="*50)
    
    current_session_id: Optional[str] = None
    
    while True:
        try:
            if current_session_id:
                prompt = f"\n[Session: {current_session_id[:8]}] You: "
            else:
                prompt = "\n[No active session] > "
                
            user_input = input(prompt).strip()
            
            if not user_input:
                continue
                
            cmd = user_input.lower()
            
            if cmd in ("exit", "quit"):
                print("Goodbye!")
                break
                
            elif cmd == "help":
                print("\nCommands:")
                print("  new session     - Start a new planning session")
                print("  resume session  - Resume an existing session")
                print("  exit            - Exit the application")
                print("  help            - Show this help message")
                print("  <any other>     - Chat with Bella (requires active session)")
                
            elif cmd == "new session":
                session = await store.create_session()
                current_session_id = session.id
                print(f"Created new session: {current_session_id}")
                print("You can now start chatting with Bella!")
                
            elif cmd == "resume session":
                sid = input("Enter session ID: ").strip()
                if not sid:
                    print("Session ID cannot be empty.")
                    continue
                session = await store.get_session(sid)
                if not session:
                    print("Session not found.")
                else:
                    current_session_id = session.id
                    print(f"Resumed session: {current_session_id}")
                    
            else:
                if not current_session_id:
                    print("No active session. Type 'new session' or 'resume session' first.")
                    continue
                    
                # Execute turn through Workflow Engine
                try:
                    # Run input guardrails via guardrail manager if needed, but since it's the CLI we can either
                    # rely on the workflow engine or call guardrails explicitly. The spec says:
                    # "Verify the complete request lifecycle: User -> Guardrails -> Workflow Engine -> ..."
                    # The FastAPI layer does this. The CLI should do it too to avoid duplicated logic, wait, 
                    # actually we should inject Guardrails check here just like API layer.
                    guardrails = container.guardrails
                    
                    # 1. Input Guardrails
                    inj_res = guardrails.check_prompt_injection(user_input)
                    if not inj_res.is_passed:
                        print(f"[System] Blocked: {inj_res.reason}")
                        continue
                        
                    jb_res = guardrails.check_jailbreak(user_input)
                    if not jb_res.is_passed:
                        print(f"[System] Blocked: {jb_res.reason}")
                        continue
                        
                    us_res = guardrails.check_unsupported_request(user_input)
                    if not us_res.is_passed:
                        print(f"[System] Blocked: {us_res.reason}")
                        continue
                    
                    # 2. Workflow Turn
                    print("\nBella is thinking...")
                    reply, state = await workflow.execute_turn(current_session_id, user_input)
                    
                    # 3. Output Guardrails
                    pii_res = guardrails.redact_pii(reply)
                    if pii_res.is_passed and pii_res.sanitized_text:
                        reply = pii_res.sanitized_text
                        
                    hal_res = guardrails.check_hallucination(reply, state)
                    if not hal_res.is_passed:
                        print(f"[System] Response blocked by guardrails: {hal_res.reason}")
                        continue
                        
                    saf_res = guardrails.check_safety(reply)
                    if not saf_res.is_passed:
                        print(f"[System] Response blocked by guardrails: {saf_res.reason}")
                        continue
                    
                    print(f"\nBella: {reply}")
                    
                except Exception as e:
                    logger.error("Error during turn execution", exc_info=True)
                    print(f"\n[System Error] {str(e)}")
                    
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break


def run_api(container: Container, host: str, port: int) -> None:
    """Run the FastAPI application using uvicorn."""
    import uvicorn
    
    # We delay import to avoid pulling in FastAPI dependencies if running CLI
    from bella.api.main import app
    
    # Pre-inject container so app lifecycle doesn't try to build a new one
    app.state.container = container
    
    print(f"Starting Bella API on {host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")


def main() -> None:
    """Application Entry Point."""
    parser = argparse.ArgumentParser(description="Bella Enterprise Wedding Planner")
    subparsers = parser.add_subparsers(dest="mode", required=True, help="Run mode")
    
    cli_parser = subparsers.add_parser("cli", help="Run the interactive CLI")
    
    api_parser = subparsers.add_parser("api", help="Run the FastAPI server")
    api_parser.add_argument("--host", type=str, default="127.0.0.1", help="API Host")
    api_parser.add_argument("--port", type=int, default=8000, help="API Port")
    
    args = parser.parse_args()
    
    # 1. Initialize Configuration
    config = BellaConfig()
    setup_logging(config)
    
    # 2. Initialize Container (Dependency Injection Root)
    container = Container(config)
    
    try:
        # 3. Bootstrap DB and LLM
        container.init_db()
        
        # We don't init LLM right away if we are missing API keys unless required
        # For simplicity, we initialize it now. It will error fast if keys are missing.
        try:
            container.init_llm()
        except ValueError as e:
            # For local testing without LLM API keys, we might fallback to fake, but per spec
            # it should be explicit. If missing, we print warning and exit or let it crash.
            logger.warning(f"LLM initialization failed: {e}. Some features may not work.")
            
        if args.mode == "cli":
            asyncio.run(run_cli(container))
        elif args.mode == "api":
            run_api(container, args.host, args.port)
            
    finally:
        # Clean shutdown
        container.close()


if __name__ == "__main__":
    main()
