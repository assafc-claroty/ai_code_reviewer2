"""Helper classes for Google model clients.

Extracts request building, response parsing, and error handling
to keep the main client class focused (Single Responsibility Principle).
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
from ai_code_reviewer.schemas.prompts import AssembledPrompt

T = TypeVar("T", bound=BaseModel)


_UNSUPPORTED_METADATA_KEYS = frozenset(
    {
        # Schema structure metadata (not property names)
        "$defs",
        "definitions",
        "title",
        "description",
        "examples",
        "default",
        # String validation constraints
        "minLength",
        "maxLength",
        "pattern",
        "format",
        # Array validation constraints
        "minItems",
        "maxItems",
        "uniqueItems",
        # Number validation constraints
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        # Object validation constraints
        "minProperties",
        "maxProperties",
        "additionalProperties",
    }
)


def _resolve_anyof(anyof_list: list[dict[str, Any]]) -> dict[str, Any]:
    """Resolve anyOf union types for Google API compatibility.

    Google's Gemini API doesn't support anyOf in response schemas.
    For optional fields (T | None), we:
    1. Extract the non-null type
    2. Add nullable: true to indicate the field can be null

    Returns:
        Dict with the non-null type and nullable: true if null was present
    """
    non_null_type: dict[str, Any] | None = None
    has_null = False

    for option in anyof_list:
        if option.get("type") == "null":
            has_null = True
        else:
            non_null_type = option

    if non_null_type is None:
        return {"type": "string", "nullable": True}

    result = dict(non_null_type)
    if has_null:
        result["nullable"] = True
    return result


def pydantic_to_google_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Convert Pydantic model to Google-compatible JSON schema.

    Handles:
    - Resolving $ref references to $defs
    - Converting anyOf unions (e.g., str | None) to single types
    - Filtering unsupported metadata keys while preserving property names
    """
    schema = model.model_json_schema()

    def simplify_schema(
        obj: dict[str, Any],
        *,
        is_properties_dict: bool = False,
    ) -> dict[str, Any]:
        """Recursively simplify schema for Google API compatibility.

        Args:
            obj: Schema object to simplify
            is_properties_dict: True when processing the 'properties' dict,
                                where keys are property names (not metadata)
        """
        result: dict[str, Any] = {}

        for key, value in obj.items():
            # Skip unsupported metadata keys, but NOT when key is a property name
            if key in _UNSUPPORTED_METADATA_KEYS and not is_properties_dict:
                continue

            # Resolve $ref references
            if key == "$ref":
                ref_path = value.split("/")[-1]
                if "$defs" in schema and ref_path in schema["$defs"]:
                    return simplify_schema(schema["$defs"][ref_path])
                continue

            # Handle anyOf unions (e.g., Optional[str] -> str | None)
            if key == "anyOf" and isinstance(value, list):
                resolved = _resolve_anyof(value)
                # Merge the resolved type into result
                simplified = simplify_schema(resolved)
                result.update(simplified)
                continue

            if isinstance(value, dict):
                # Track when we're entering the 'properties' dict
                next_is_properties = key == "properties"
                result[key] = simplify_schema(value, is_properties_dict=next_is_properties)
            elif isinstance(value, list):
                result[key] = [
                    simplify_schema(item) if isinstance(item, dict) else item for item in value
                ]
            else:
                result[key] = value

        return result

    return simplify_schema(schema)


class GoogleRequestBuilder:
    """Builds request parameters for Google APIs."""

    def build_contents(self, prompt: AssembledPrompt) -> list[dict[str, Any]]:
        """Build Google-style content format from prompt.

        Args:
            prompt: Assembled prompt with system and user content

        Returns:
            List of content dictionaries for Google API
        """
        return [
            {"role": "user", "parts": [{"text": f"{prompt.system_prompt}\n\n{prompt.user_prompt}"}]}
        ]

    def build_base_generation_kwargs(
        self,
        temperature: float,
        max_output_tokens: int,
        top_p: float,
        top_k: int | None,
        response_mime_type: str | None = None,
    ) -> dict[str, Any]:
        """Build common generation config kwargs.

        Args:
            temperature: Sampling temperature
            max_output_tokens: Maximum output tokens
            top_p: Top-p sampling parameter
            top_k: Top-k sampling parameter
            response_mime_type: Optional MIME type for response

        Returns:
            Dictionary of kwargs for generation config
        """
        kwargs: dict[str, Any] = {
            "temperature": temperature,
            "max_output_tokens": max_output_tokens,
            "top_p": top_p,
            "top_k": top_k,
        }

        if response_mime_type:
            kwargs["response_mime_type"] = response_mime_type

        return kwargs


class GoogleResponseParser:
    """Parses responses from Google APIs."""

    def extract_usage(self, response: Any) -> TokenUsage:
        """Extract token usage from Google API response.

        Args:
            response: Response from Google API

        Returns:
            Token usage statistics
        """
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
        """Extract finish reason from response.

        Args:
            response: Response from Google API

        Returns:
            Finish reason string
        """
        try:
            return response.candidates[0].finish_reason.name if response.candidates else "unknown"
        except (AttributeError, IndexError):
            return "unknown"

    def parse_structured_output(
        self,
        raw_text: str,
        output_schema: type[T],
        model_name: str,
    ) -> T:
        """Parse and validate JSON response against schema.

        Args:
            raw_text: Raw JSON text from API
            output_schema: Pydantic model class for validation
            model_name: Model name for error messages

        Returns:
            Validated Pydantic model instance

        Raises:
            SchemaValidationError: If parsing or validation fails
        """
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
    """Handles errors from Google APIs."""

    def __init__(self, model_name: str) -> None:
        """Initialize error handler.

        Args:
            model_name: Name of the model for error messages
        """
        self._model_name = model_name

    def handle_error(self, error: Exception) -> NoReturn:
        """Convert Google API errors to ModelError types.

        Args:
            error: Original exception

        Raises:
            RateLimitError: If rate limited
            ContextLengthError: If context too long
            ModelError: For other errors
        """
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
