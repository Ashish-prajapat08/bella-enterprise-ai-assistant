"""FastAPI Application Main (§27).

App lifecycle, global exception handlers, and server instantiation.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from bella.api.routes import router
from bella.container import Container

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup/shutdown lifecycle hooks."""
    # Initialization occurs externally before running the app for injection flexibility,
    # or we can construct it here if running standalone.
    # We assume the container is injected into app.state before startup if running tests.
    if not hasattr(app.state, "container") or app.state.container is None:
        container = Container.from_env()
        container.init_db()
        container.init_llm()
        app.state.container = container
        
    yield
    
    # Shutdown
    if hasattr(app.state, "container") and app.state.container is not None:
        app.state.container.close()


app = FastAPI(
    title="Bella Enterprise API",
    version="1.0.0",
    description="API for the Bella Planning Assistant.",
    lifespan=lifespan
)

# Include routes
app.include_router(router)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Fallback global exception handler to ensure JSON structure."""
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal Server Error", "type": str(type(exc).__name__)}
    )
