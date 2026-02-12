"""Unified Google GenAI client for both Google AI Studio and Vertex AI.

This module provides a single client class that works with both platforms
using the new unified google-genai SDK.
"""

import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, TypeVar

import structlog
from google import genai
from google.genai import types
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
from ai_code_reviewer.llm.helpers import (
    GoogleErrorHandler,
    GoogleResponseParser,
)
from ai_code_reviewer.schemas.prompts import AssembledPrompt

logger = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


class GoogleGenAIClient(ModelClient):
    """Unified Google GenAI client for Google AI Studio and Vertex AI.

    Uses the new google-genai SDK which provides a single interface for both
    platforms. Platform selection is done at initialization time.

    Example:
        # For Google AI Studio (development)
        client = GoogleGenAIClient(
            model_name="gemini-2.5-flash",
            api_key="your-api-key",
        )

        # For Vertex AI (production)
        client = GoogleGenAIClient(
            model_name="gemini-2.5-flash",
            vertexai=True,
            project="your-project",
            location="us-central1",
        )
    """

    _TRUNCATION_FINISH_REASONS = frozenset({"MAX_TOKENS", "LENGTH", "max_tokens", "length"})
    _COMPLETE_FINISH_REASONS = frozenset({"STOP", "stop", "end_turn"})

    def __init__(
        self,
        model_name: str,
        *,
        api_key: str | None = None,
        vertexai: bool = False,
        project: str | None = None,
        location: str = "us-central1",
        default_config: GenerationConfig | None = None,
    ) -> None:
        self._model_name = model_name
        self._default_config = default_config or GenerationConfig()
        self._vertexai = vertexai

        if vertexai:
            if not project:
                raise ValueError("project is required for Vertex AI")
            self._client = genai.Client(vertexai=True, project=project, location=location)
            self._logger = logger.bind(
                model=model_name,
                provider="vertex_ai",
                project=project,
                location=location,
            )
        else:
            if not api_key:
                raise ValueError("api_key is required for Google AI Studio")
            self._client = genai.Client(api_key=api_key)
            self._logger = logger.bind(model=model_name, provider="google_ai_studio")

        self._response_parser = GoogleResponseParser()
        self._error_handler = GoogleErrorHandler(model_name)

    @property
    def model_name(self) -> str:
        return self._model_name

    async def validate_credentials(self) -> None:
        """Validate API credentials by making a minimal API call.

        Raises:
            Exception: If credentials are invalid or API is unreachable.
        """
        await self._client.aio.models.count_tokens(
            model=self._model_name,
            contents="test",
        )

    def _build_contents(self, prompt: AssembledPrompt) -> str:
        """Build content string from prompt."""
        return f"{prompt.system_prompt}\n\n{prompt.user_prompt}"

    def _build_generation_config(
        self,
        config: GenerationConfig,
        *,
        response_mime_type: str | None = None,
        response_schema: type[BaseModel] | None = None,
    ) -> types.GenerateContentConfig:
        """Build generation config for the API."""
        kwargs: dict[str, Any] = {
            "temperature": config.temperature,
            "max_output_tokens": config.max_output_tokens,
            "top_p": config.top_p,
        }

        if config.top_k is not None:
            kwargs["top_k"] = config.top_k

        if response_mime_type:
            kwargs["response_mime_type"] = response_mime_type

        if response_schema:
            kwargs["response_schema"] = response_schema

        return types.GenerateContentConfig(**kwargs)

    async def generate(
        self,
        prompt: AssembledPrompt,
        output_schema: type[T],
        config: GenerationConfig | None = None,
    ) -> GenerationResult[T]:
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)
        gen_config = self._build_generation_config(
            effective_config,
            response_mime_type="application/json",
            response_schema=output_schema,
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
        gen_config: types.GenerateContentConfig,
    ) -> tuple[Any, int]:
        """Call the model and return response with latency."""
        contents = self._build_contents(prompt)
        start_time = time.monotonic()

        self._logger.debug(
            "Generating output",
            system_prompt_length=len(prompt.system_prompt),
            user_prompt_length=len(prompt.user_prompt),
        )

        response = await self._client.aio.models.generate_content(
            model=self._model_name,
            contents=contents,
            config=gen_config,
        )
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
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)
        gen_config = self._build_generation_config(effective_config)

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
        effective_config = config or GenerationConfig.from_prompt_params(prompt.parameters)
        gen_config = self._build_generation_config(effective_config)
        contents = self._build_contents(prompt)

        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=self._model_name,
                contents=contents,
                config=gen_config,
            )
            async for chunk in stream:
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            self._error_handler.handle_error(e)

    async def count_tokens(self, text: str) -> int:
        try:
            result = await self._client.aio.models.count_tokens(
                model=self._model_name,
                contents=text,
            )
            return int(result.total_tokens or 0)
        except Exception as e:
            self._logger.warning("Token counting failed, using estimate", error=str(e))
            return len(text) // 4
