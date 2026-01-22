"""FastAPI application entry point."""

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ai_code_reviewer import __version__
from ai_code_reviewer.api.routes import router as api_router
from ai_code_reviewer.api.webhooks import router as webhook_router
from ai_code_reviewer.config import get_settings
from ai_code_reviewer.observability.logging import configure_logging

# Configure structured logging
configure_logging()

logger = structlog.get_logger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="AI Code Reviewer",
        description="AI-powered code review agent using Google Gemini",
        version=__version__,
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
    )

    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.debug else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(webhook_router)
    app.include_router(api_router)

    @app.on_event("startup")
    async def startup_event() -> None:
        """Initialize resources on startup."""
        logger.info(
            "Starting AI Code Reviewer",
            version=__version__,
            environment=settings.app_env,
        )

        # Load prompts
        from ai_code_reviewer.prompts.store import PromptStore

        store = PromptStore(settings.prompts_dir)
        store.load_all()
        logger.info("Prompts loaded", count=len(store.list_prompts()))

    @app.on_event("shutdown")
    async def shutdown_event() -> None:
        """Clean up resources on shutdown."""
        logger.info("Shutting down AI Code Reviewer")

        # Close Redis connection pool
        from ai_code_reviewer.api.dependencies import close_redis_pool

        await close_redis_pool()
        logger.debug("Redis connection pool closed")

    @app.get("/")
    async def root() -> dict[str, str]:
        """Root endpoint."""
        return {
            "name": "AI Code Reviewer",
            "version": __version__,
            "status": "running",
        }

    return app


# Create application instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "ai_code_reviewer.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        workers=settings.workers,
    )
