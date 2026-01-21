"""Base LLM client protocol and shared types."""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, TypeVar

from pydantic import BaseModel

from ai_code_reviewer.schemas.prompts import AssembledPrompt, PromptParameters

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class GenerationConfig:
    """Configuration for LLM generation."""

    temperature: float = 0.1
    max_output_tokens: int = 24000
    top_p: float = 0.95
    top_k: int | None = None
    stop_sequences: list[str] = field(default_factory=list)
    timeout_seconds: float = 120.0

    @classmethod
    def from_prompt_params(cls, params: PromptParameters) -> "GenerationConfig":
        """Create config from prompt parameters."""
        return cls(
            temperature=params.temperature,
            max_output_tokens=params.max_output_tokens,
            top_p=params.top_p,
            top_k=params.top_k,
        )


@dataclass
class TokenUsage:
    """Token usage statistics."""

    input_tokens: int
    output_tokens: int
    total_tokens: int

    @property
    def estimated_cost_usd(self) -> float:
        """Estimate cost in USD (Gemini 2.5 Flash pricing as baseline)."""
        # Gemini 2.5 Flash: $0.30/1M input, $2.50/1M output
        input_cost = (self.input_tokens / 1_000_000) * 0.30
        output_cost = (self.output_tokens / 1_000_000) * 2.50
        return input_cost + output_cost


def _utc_now() -> datetime:
    """Return current UTC time with timezone info."""
    return datetime.now(UTC)


# Finish reasons indicating successful completion
_COMPLETE_FINISH_REASONS = frozenset({"stop", "STOP", "end_turn"})


def _is_complete(finish_reason: str) -> bool:
    """Check if generation completed normally.

    Shared logic for checking completion status (DRY principle).

    Args:
        finish_reason: The finish reason from the LLM response

    Returns:
        True if the finish reason indicates successful completion
    """
    return finish_reason in _COMPLETE_FINISH_REASONS


@dataclass
class GenerationResult[T: BaseModel]:
    """Result from LLM generation with structured output."""

    content: T
    raw_text: str
    usage: TokenUsage
    model: str
    finish_reason: str
    latency_ms: int
    timestamp: datetime = field(default_factory=_utc_now)

    @property
    def is_complete(self) -> bool:
        """Check if generation completed normally."""
        return _is_complete(self.finish_reason)


@dataclass
class TextGenerationResult:
    """Result from LLM text generation (no structured output)."""

    content: str
    raw_text: str
    usage: TokenUsage
    model: str
    finish_reason: str
    latency_ms: int
    timestamp: datetime = field(default_factory=_utc_now)

    @property
    def is_complete(self) -> bool:
        """Check if generation completed normally."""
        return _is_complete(self.finish_reason)


class ModelClient(ABC):
    """Abstract base class for LLM clients."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Get the model name."""

    @abstractmethod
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
            ModelError: If generation fails
            ValidationError: If output doesn't match schema
        """

    @abstractmethod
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

    @abstractmethod
    def generate_streaming(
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

    @abstractmethod
    async def count_tokens(self, text: str) -> int:
        """Count tokens in text.

        Args:
            text: The text to count tokens for

        Returns:
            Number of tokens
        """

    async def __aenter__(self) -> "ModelClient":
        """Async context manager entry."""
        return self

    async def __aexit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: Any,
    ) -> None:
        """Async context manager exit."""
        await self.close()

    async def close(self) -> None:  # noqa: B027 - intentionally non-abstract default
        """Clean up resources.

        Override in subclasses that need cleanup.
        Default implementation does nothing.
        """


class ModelError(Exception):
    """Base exception for model errors."""

    def __init__(
        self,
        message: str,
        *,
        model: str | None = None,
        is_retryable: bool = False,
        original_error: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.model = model
        self.is_retryable = is_retryable
        self.original_error = original_error


class RateLimitError(ModelError):
    """Rate limit exceeded."""

    def __init__(self, message: str, retry_after_seconds: int | None = None, **kwargs: Any) -> None:
        super().__init__(message, is_retryable=True, **kwargs)
        self.retry_after_seconds = retry_after_seconds


class ContextLengthError(ModelError):
    """Context length exceeded."""

    def __init__(self, message: str, max_tokens: int | None = None, **kwargs: Any) -> None:
        super().__init__(message, is_retryable=False, **kwargs)
        self.max_tokens = max_tokens


class SchemaValidationError(ModelError):
    """Output schema validation failed."""

    def __init__(self, message: str, raw_output: str | None = None, **kwargs: Any) -> None:
        super().__init__(message, is_retryable=False, **kwargs)
        self.raw_output = raw_output


class OutputTruncatedError(ModelError):
    """Output was truncated before completion."""

    def __init__(
        self,
        message: str,
        finish_reason: str,
        raw_output: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(message, is_retryable=True, **kwargs)
        self.finish_reason = finish_reason
        self.raw_output = raw_output
