"""Alternative entry point for the FastAPI application."""

from ai_code_reviewer.main import app

# Re-export app for uvicorn
__all__ = ["app"]
