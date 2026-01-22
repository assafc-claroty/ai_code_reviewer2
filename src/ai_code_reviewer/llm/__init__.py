"""LLM abstraction layer for model backends.

This module provides:
- Abstract ModelClient interface for any LLM provider
- Unified GoogleGenAIClient for Google AI Studio and Vertex AI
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
from ai_code_reviewer.llm.client import GoogleGenAIClient
from ai_code_reviewer.llm.factory import (
    ModelClientRegistry,
    create_model_client,
    get_provider_from_settings,
)
from ai_code_reviewer.llm.retry import RateLimiter, RetryableModelClient, with_retry

__all__ = [
    "ContextLengthError",
    "GenerationConfig",
    "GenerationResult",
    "GoogleGenAIClient",
    "ModelClient",
    "ModelClientRegistry",
    "ModelError",
    "RateLimitError",
    "RateLimiter",
    "RetryableModelClient",
    "SchemaValidationError",
    "TextGenerationResult",
    "TokenUsage",
    "create_model_client",
    "get_provider_from_settings",
    "with_retry",
]
