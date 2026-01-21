"""Base class for Google model clients (Gemini, Vertex AI).

Provides shared functionality for Google's generative AI APIs,
following the Open/Closed Principle for extensibility.
"""

import time
from abc import abstractmethod
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, TypeVar

import structlog
from pydantic import BaseModel

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    GenerationConfig,
    GenerationResult,
    ModelClient,
    ModelError,
    OutputTruncatedError,
    RateLimitError,
    SchemaValidationError,
    TextGenerationResult,
)
from ai_code_reviewer.llm.google_helpers import (
    GoogleErrorHandler,
    GoogleRequestBuilder,
    GoogleResponseParser,
    pydantic_to_google_schema,
)
from ai_code_reviewer.schemas.prompts import AssembledPrompt

logger = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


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
        self._request_builder = GoogleRequestBuilder()
        self._response_parser = GoogleResponseParser()
        self._error_handler = GoogleErrorHandler(model_name)

    @property
    def model_name(self) -> str:
        """Get the model name."""
        return self._model_name

    @abstractmethod
    def _get_model(self) -> Any:
        """Get the underlying model instance."""

    @abstractmethod
    def _create_generation_config(
        self,
        config: GenerationConfig,
        response_mime_type: str | None = None,
        response_schema: dict[str, Any] | None = None,
    ) -> Any:
        """Create provider-specific generation config."""

    def _build_base_generation_kwargs(
        self,
        config: GenerationConfig,
        response_mime_type: str | None = None,
    ) -> dict[str, Any]:
        """Build common generation config kwargs."""
        return self._request_builder.build_base_generation_kwargs(
            temperature=config.temperature,
            max_output_tokens=config.max_output_tokens,
            top_p=config.top_p,
            top_k=config.top_k,
            response_mime_type=response_mime_type,
        )

    async def generate(
        self,
        prompt: AssembledPrompt,
        output_schema: type[T],
        config: GenerationConfig | None = None,
    ) -> GenerationResult[T]:
        """Generate structured output from prompt."""
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)
        gen_config = self._create_generation_config(
            effective_config,
            response_mime_type="application/json",
            response_schema=pydantic_to_google_schema(output_schema),
        )

        try:
            response, latency_ms = await self._call_model(prompt, gen_config)
            return self._build_structured_result(response, output_schema, latency_ms)
        except (
            SchemaValidationError,
            RateLimitError,
            ContextLengthError,
            OutputTruncatedError,
            ModelError,
        ):
            raise
        except Exception as e:
            self._error_handler.handle_error(e)

    async def _call_model(
        self,
        prompt: AssembledPrompt,
        gen_config: Any,
    ) -> tuple[Any, int]:
        """Call the model and return response with latency."""
        contents = self._request_builder.build_contents(prompt)
        start_time = time.monotonic()

        self._logger.debug(
            "Generating output",
            system_prompt_length=len(prompt.system_prompt),
            user_prompt_length=len(prompt.user_prompt),
        )

        model = self._get_model()
        response = await model.generate_content_async(contents, generation_config=gen_config)
        latency_ms = int((time.monotonic() - start_time) * 1000)

        return response, latency_ms

    def _build_structured_result(
        self,
        response: Any,
        output_schema: type[T],
        latency_ms: int,
    ) -> GenerationResult[T]:
        """Build structured generation result from response."""
        raw_text = response.text
        finish_reason = self._response_parser.get_finish_reason(response)

        self._check_finish_reason(finish_reason, raw_text)

        content = self._response_parser.parse_structured_output(
            raw_text, output_schema, self._model_name
        )
        usage = self._response_parser.extract_usage(response)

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
            finish_reason=finish_reason,
            latency_ms=latency_ms,
            timestamp=datetime.now(UTC),
        )

    _TRUNCATION_FINISH_REASONS = frozenset({"MAX_TOKENS", "LENGTH", "max_tokens", "length"})
    _COMPLETE_FINISH_REASONS = frozenset({"STOP", "stop", "end_turn"})

    def _check_finish_reason(self, finish_reason: str, raw_text: str) -> None:
        """Check if generation completed successfully or was truncated."""
        if finish_reason in self._TRUNCATION_FINISH_REASONS:
            self._logger.warning(
                "Output truncated due to token limit",
                finish_reason=finish_reason,
                output_length=len(raw_text),
            )
            raise OutputTruncatedError(
                f"Output truncated: finish_reason={finish_reason}",
                finish_reason=finish_reason,
                raw_output=raw_text,
                model=self._model_name,
            )

        if finish_reason not in self._COMPLETE_FINISH_REASONS:
            self._logger.warning(
                "Unexpected finish reason",
                finish_reason=finish_reason,
            )

    async def generate_text(
        self,
        prompt: AssembledPrompt,
        config: GenerationConfig | None = None,
    ) -> TextGenerationResult:
        """Generate plain text from prompt."""
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)
        gen_config = self._create_generation_config(effective_config)

        try:
            response, latency_ms = await self._call_model(prompt, gen_config)
            return self._build_text_result(response, latency_ms)
        except Exception as e:
            self._error_handler.handle_error(e)

    def _build_text_result(self, response: Any, latency_ms: int) -> TextGenerationResult:
        """Build text generation result from response."""
        raw_text = response.text
        usage = self._response_parser.extract_usage(response)

        return TextGenerationResult(
            content=raw_text,
            raw_text=raw_text,
            usage=usage,
            model=self._model_name,
            finish_reason=self._response_parser.get_finish_reason(response),
            latency_ms=latency_ms,
            timestamp=datetime.now(UTC),
        )

    async def generate_streaming(
        self,
        prompt: AssembledPrompt,
        config: GenerationConfig | None = None,
    ) -> AsyncIterator[str]:
        """Stream text generation."""
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)
        gen_config = self._create_generation_config(effective_config)
        contents = self._request_builder.build_contents(prompt)

        try:
            model = self._get_model()
            response = await model.generate_content_async(
                contents, generation_config=gen_config, stream=True
            )

            async for chunk in response:
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            self._error_handler.handle_error(e)

    async def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        try:
            model = self._get_model()
            result = await model.count_tokens_async(text)
            return int(result.total_tokens)
        except Exception as e:
            self._logger.warning("Token counting failed, using estimate", error=str(e))
            return len(text) // 4
