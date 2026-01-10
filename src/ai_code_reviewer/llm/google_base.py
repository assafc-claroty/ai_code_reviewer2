"""Base class for Google model clients (Gemini, Vertex AI).

Provides shared functionality for Google's generative AI APIs,
following the Open/Closed Principle for extensibility.
"""

import json
import time
from abc import abstractmethod
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, NoReturn, TypeVar

import structlog
from pydantic import BaseModel, ValidationError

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
from ai_code_reviewer.schemas.prompts import AssembledPrompt

logger = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


def pydantic_to_google_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Convert Pydantic model to Google-compatible JSON schema.

    Args:
        model: Pydantic model class

    Returns:
        Simplified JSON schema compatible with Google APIs
    """
    schema = model.model_json_schema()

    def simplify_schema(obj: dict[str, Any]) -> dict[str, Any]:
        """Recursively simplify schema for Google APIs."""
        result: dict[str, Any] = {}

        for key, value in obj.items():
            # Skip unsupported keys
            if key in ("$defs", "definitions", "title", "description", "examples", "default"):
                continue

            if key == "$ref":
                # Resolve references - Google APIs don't support $ref
                ref_path = value.split("/")[-1]
                if "$defs" in schema and ref_path in schema["$defs"]:
                    return simplify_schema(schema["$defs"][ref_path])
                continue

            if isinstance(value, dict):
                result[key] = simplify_schema(value)
            elif isinstance(value, list):
                result[key] = [
                    simplify_schema(item) if isinstance(item, dict) else item for item in value
                ]
            else:
                result[key] = value

        return result

    return simplify_schema(schema)


class BaseGoogleModelClient(ModelClient):
    """Abstract base class for Google model clients.

    Provides shared functionality for Gemini (Google AI Studio) and Vertex AI clients.
    Subclasses must implement the model-specific initialization and API calls.
    """

    def __init__(
        self,
        model_name: str,
        default_config: GenerationConfig | None = None,
    ) -> None:
        """Initialize base Google model client.

        Args:
            model_name: Name of the model to use
            default_config: Default generation configuration
        """
        self._model_name = model_name
        self._default_config = default_config or GenerationConfig()
        self._logger = logger.bind(model=model_name)

    @property
    def model_name(self) -> str:
        """Get the model name."""
        return self._model_name

    @abstractmethod
    def _get_model(self) -> Any:
        """Get the underlying model instance.

        Returns:
            The model object specific to the implementation
        """
        ...

    def _build_base_generation_kwargs(
        self,
        config: GenerationConfig,
        response_mime_type: str | None = None,
    ) -> dict[str, Any]:
        """Build common generation config kwargs.

        Centralizes the common kwargs construction to avoid duplication
        between Gemini and Vertex AI implementations (DRY principle).

        Args:
            config: Generation configuration
            response_mime_type: Optional MIME type for response

        Returns:
            Dictionary of kwargs for generation config
        """
        kwargs: dict[str, Any] = {
            "temperature": config.temperature,
            "max_output_tokens": config.max_output_tokens,
            "top_p": config.top_p,
            "top_k": config.top_k,
        }

        if response_mime_type:
            kwargs["response_mime_type"] = response_mime_type

        return kwargs

    @abstractmethod
    def _create_generation_config(
        self,
        config: GenerationConfig,
        response_mime_type: str | None = None,
        response_schema: dict[str, Any] | None = None,
    ) -> Any:
        """Create provider-specific generation config.

        Args:
            config: Generation configuration
            response_mime_type: Optional MIME type for response
            response_schema: Optional JSON schema for response

        Returns:
            Provider-specific configuration object
        """
        ...

    def _build_contents(self, prompt: AssembledPrompt) -> list[dict[str, Any]]:
        """Build Google-style content format from prompt.

        Args:
            prompt: Assembled prompt with system and user content

        Returns:
            List of content dictionaries for Google API
        """
        return [
            {"role": "user", "parts": [{"text": f"{prompt.system_prompt}\n\n{prompt.user_prompt}"}]}
        ]

    def _extract_usage(self, response: Any) -> TokenUsage:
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
            # Fallback if usage metadata not available
            return TokenUsage(input_tokens=0, output_tokens=0, total_tokens=0)

    def _get_finish_reason(self, response: Any) -> str:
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

    def _handle_error(self, error: Exception) -> NoReturn:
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

    async def generate(
        self,
        prompt: AssembledPrompt,
        output_schema: type[T],
        config: GenerationConfig | None = None,
    ) -> GenerationResult[T]:
        """Generate structured output from prompt.

        Args:
            prompt: The assembled prompt with system and user content
            output_schema: Pydantic model class for structured output
            config: Optional generation configuration

        Returns:
            GenerationResult containing the parsed output and metadata

        Raises:
            SchemaValidationError: If output doesn't match schema
            RateLimitError: If rate limited
            ContextLengthError: If context too long
            ModelError: For other generation errors
        """
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)

        # Build provider-specific generation config
        gen_config = self._create_generation_config(
            effective_config,
            response_mime_type="application/json",
            response_schema=pydantic_to_google_schema(output_schema),
        )

        contents = self._build_contents(prompt)
        start_time = time.monotonic()

        try:
            self._logger.debug(
                "Generating structured output",
                schema=output_schema.__name__,
                system_prompt_length=len(prompt.system_prompt),
                user_prompt_length=len(prompt.user_prompt),
            )

            model = self._get_model()
            response = await model.generate_content_async(
                contents,
                generation_config=gen_config,
            )

            latency_ms = int((time.monotonic() - start_time) * 1000)
            raw_text = response.text

            # Parse JSON and validate against schema
            try:
                parsed_data = json.loads(raw_text)
                content = output_schema.model_validate(parsed_data)
            except json.JSONDecodeError as e:
                raise SchemaValidationError(
                    f"Invalid JSON in response: {e}",
                    raw_output=raw_text,
                    model=self._model_name,
                ) from e
            except ValidationError as e:
                raise SchemaValidationError(
                    f"Response doesn't match schema: {e}",
                    raw_output=raw_text,
                    model=self._model_name,
                ) from e

            usage = self._extract_usage(response)

            self._logger.info(
                "Generation complete",
                latency_ms=latency_ms,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
            )

            return GenerationResult(
                content=content,
                raw_text=raw_text,
                usage=usage,
                model=self._model_name,
                finish_reason=self._get_finish_reason(response),
                latency_ms=latency_ms,
                timestamp=datetime.now(UTC),
            )

        except (SchemaValidationError, RateLimitError, ContextLengthError, ModelError):
            raise
        except Exception as e:
            self._handle_error(e)

    async def generate_text(
        self,
        prompt: AssembledPrompt,
        config: GenerationConfig | None = None,
    ) -> TextGenerationResult:
        """Generate plain text from prompt.

        Args:
            prompt: The assembled prompt
            config: Optional generation configuration

        Returns:
            TextGenerationResult containing the text output
        """
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)

        gen_config = self._create_generation_config(effective_config)
        contents = self._build_contents(prompt)
        start_time = time.monotonic()

        try:
            model = self._get_model()
            response = await model.generate_content_async(
                contents,
                generation_config=gen_config,
            )

            latency_ms = int((time.monotonic() - start_time) * 1000)
            raw_text = response.text
            usage = self._extract_usage(response)

            return TextGenerationResult(
                content=raw_text,
                raw_text=raw_text,
                usage=usage,
                model=self._model_name,
                finish_reason=self._get_finish_reason(response),
                latency_ms=latency_ms,
                timestamp=datetime.now(UTC),
            )

        except Exception as e:
            self._handle_error(e)

    async def generate_streaming(
        self,
        prompt: AssembledPrompt,
        config: GenerationConfig | None = None,
    ) -> AsyncIterator[str]:
        """Stream text generation.

        Args:
            prompt: The assembled prompt
            config: Optional generation configuration

        Yields:
            Text chunks as they are generated
        """
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)

        gen_config = self._create_generation_config(effective_config)
        contents = self._build_contents(prompt)

        try:
            model = self._get_model()
            response = await model.generate_content_async(
                contents,
                generation_config=gen_config,
                stream=True,
            )

            async for chunk in response:
                if chunk.text:
                    yield chunk.text

        except Exception as e:
            self._handle_error(e)

    async def count_tokens(self, text: str) -> int:
        """Count tokens in text.

        Args:
            text: The text to count tokens for

        Returns:
            Number of tokens
        """
        try:
            model = self._get_model()
            result = await model.count_tokens_async(text)
            return result.total_tokens
        except Exception as e:
            self._logger.warning("Token counting failed, using estimate", error=str(e))
            # Rough estimate: ~4 chars per token
            return len(text) // 4
