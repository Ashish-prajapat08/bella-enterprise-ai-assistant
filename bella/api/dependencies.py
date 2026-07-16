"""FastAPI Dependency Injection (§27).

Provides dependency overrides for tests and live execution.
The actual container is managed by the FastAPI app state.
"""
from fastapi import Request
from bella.container import Container

def get_container(request: Request) -> Container:
    """Dependency to extract the active Container from app state."""
    # In FastAPI, app state can hold the global container initialized at startup.
    return request.app.state.container
