"""LLM abstraction layer for model backends.

This module provides:
- Abstract ModelClient interface for any LLM provider
- Concrete implementations for Google AI (Gemini, Vertex AI)
- Registry pattern for extensible provider support
- Retry and rate limiting utilities
"""

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    GenerationConfig,
    GenerationResult,
    ModelClient,
    ModelError,
    RateLimitError,
    SchemaValidationError,
    TextGenerationResult,
    TokenUsage,
)
from ai_code_reviewer.llm.factory import (
    ModelClientRegistry,
    create_model_client,
    get_provider_from_settings,
)
from ai_code_reviewer.llm.gemini import GeminiClient
from ai_code_reviewer.llm.google_base import BaseGoogleModelClient
from ai_code_reviewer.llm.retry import RateLimiter, RetryableModelClient, with_retry
from ai_code_reviewer.llm.vertex import VertexAIClient

__all__ = [
    "BaseGoogleModelClient",
    "ContextLengthError",
    "GeminiClient",
    "GenerationConfig",
    "GenerationResult",
    "ModelClient",
    "ModelClientRegistry",
    "ModelError",
    "RateLimitError",
    "RateLimiter",
    "RetryableModelClient",
    "SchemaValidationError",
    "TextGenerationResult",
    "TokenUsage",
    "VertexAIClient",
    "create_model_client",
    "get_provider_from_settings",
    "with_retry",
]
