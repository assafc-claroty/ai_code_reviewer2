"""Helper classes for Google GenAI clients.

Extracts response parsing and error handling to keep the main client class
focused (Single Responsibility Principle).
"""

import json
from typing import Any, NoReturn, TypeVar

from pydantic import BaseModel, ValidationError

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    ModelError,
    RateLimitError,
    SchemaValidationError,
    TokenUsage,
)

T = TypeVar("T", bound=BaseModel)


class GoogleResponseParser:
    """Parses responses from Google GenAI APIs."""

    def extract_usage(self, response: Any) -> TokenUsage:
        """Extract token usage from Google API response."""
        try:
            usage_metadata = response.usage_metadata
            return TokenUsage(
                input_tokens=usage_metadata.prompt_token_count,
                output_tokens=usage_metadata.candidates_token_count,
                total_tokens=usage_metadata.total_token_count,
            )
        except (AttributeError, TypeError):
            return TokenUsage(input_tokens=0, output_tokens=0, total_tokens=0)

    def get_finish_reason(self, response: Any) -> str:
        """Extract finish reason from response."""
        try:
            if response.candidates:
                finish_reason = response.candidates[0].finish_reason
                if hasattr(finish_reason, "name"):
                    return str(finish_reason.name)
                return str(finish_reason)
            return "unknown"
        except (AttributeError, IndexError):
            return "unknown"

    def parse_structured_output(
        self,
        raw_text: str,
        output_schema: type[T],
        model_name: str,
    ) -> T:
        """Parse and validate JSON response against schema."""
        try:
            parsed_data = json.loads(raw_text)
            return output_schema.model_validate(parsed_data)
        except json.JSONDecodeError as e:
            raise SchemaValidationError(
                f"Invalid JSON in response: {e}",
                raw_output=raw_text,
                model=model_name,
            ) from e
        except ValidationError as e:
            raise SchemaValidationError(
                f"Response doesn't match schema: {e}",
                raw_output=raw_text,
                model=model_name,
            ) from e


class GoogleErrorHandler:
    """Handles errors from Google GenAI APIs."""

    def __init__(self, model_name: str) -> None:
        self._model_name = model_name

    def handle_error(self, error: Exception) -> NoReturn:
        """Convert Google API errors to ModelError types."""
        error_str = str(error).lower()

        if "rate limit" in error_str or "quota" in error_str or "429" in error_str:
            raise RateLimitError(
                f"Rate limit exceeded: {error}",
                model=self._model_name,
                original_error=error,
            ) from error

        if "context length" in error_str or "too long" in error_str or "token" in error_str:
            raise ContextLengthError(
                f"Context too long: {error}",
                model=self._model_name,
                original_error=error,
            ) from error

        raise ModelError(
            f"Generation failed: {error}",
            model=self._model_name,
            is_retryable="timeout" in error_str or "unavailable" in error_str,
            original_error=error,
        ) from error
