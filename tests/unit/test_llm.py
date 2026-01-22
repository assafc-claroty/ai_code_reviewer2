"""Tests for LLM components."""

import pytest

from ai_code_reviewer.llm.base import (
    GenerationConfig,
    ModelError,
    OutputTruncatedError,
    RateLimitError,
    TokenUsage,
)
from ai_code_reviewer.llm.retry import (
    RateLimiter,
    is_retryable_error,
)


class TestGenerationConfig:
    """Tests for GenerationConfig."""

    def test_default_values(self) -> None:
        """Test default configuration values."""
        config = GenerationConfig()

        assert config.temperature == 0.1
        assert config.max_output_tokens == 24000
        assert config.top_p == 0.95
        assert config.top_k is None

    def test_from_prompt_params(self) -> None:
        """Test creating config from prompt parameters."""
        from ai_code_reviewer.schemas.prompts import PromptParameters

        params = PromptParameters(
            temperature=0.5,
            max_output_tokens=4096,
            top_p=0.9,
        )

        config = GenerationConfig.from_prompt_params(params)

        assert config.temperature == 0.5
        assert config.max_output_tokens == 4096
        assert config.top_p == 0.9


class TestTokenUsage:
    """Tests for TokenUsage."""

    def test_token_counts(self) -> None:
        """Test token count tracking."""
        usage = TokenUsage(
            input_tokens=1000,
            output_tokens=500,
            total_tokens=1500,
        )

        assert usage.input_tokens == 1000
        assert usage.output_tokens == 500
        assert usage.total_tokens == 1500

    def test_estimated_cost(self) -> None:
        """Test cost estimation."""
        usage = TokenUsage(
            input_tokens=1_000_000,
            output_tokens=100_000,
            total_tokens=1_100_000,
        )

        # Gemini 2.5 Flash: $0.30/1M input, $2.50/1M output
        expected_cost = 0.30 + 0.25  # $0.55

        assert abs(usage.estimated_cost_usd - expected_cost) < 0.001


class TestModelError:
    """Tests for model errors."""

    def test_model_error_attributes(self) -> None:
        """Test ModelError attributes."""
        error = ModelError(
            "Test error",
            model="gemini-2.5-flash",
            is_retryable=True,
        )

        assert str(error) == "Test error"
        assert error.model == "gemini-2.5-flash"
        assert error.is_retryable is True

    def test_rate_limit_error(self) -> None:
        """Test RateLimitError."""
        error = RateLimitError(
            "Rate limit exceeded",
            retry_after_seconds=60,
        )

        assert error.is_retryable is True
        assert error.retry_after_seconds == 60

    def test_output_truncated_error(self) -> None:
        """Test OutputTruncatedError."""
        error = OutputTruncatedError(
            "Output truncated",
            finish_reason="MAX_TOKENS",
            raw_output='{"partial": "json',
            model="gemini-2.5-flash",
        )

        assert error.is_retryable is True
        assert error.finish_reason == "MAX_TOKENS"
        assert error.raw_output == '{"partial": "json'
        assert error.model == "gemini-2.5-flash"

    def test_output_truncated_error_is_retryable(self) -> None:
        """Test that OutputTruncatedError is always retryable."""
        error = OutputTruncatedError(
            "Output truncated",
            finish_reason="LENGTH",
        )

        assert is_retryable_error(error) is True


class TestRetryLogic:
    """Tests for retry utilities."""

    def test_is_retryable_error_model_error(self) -> None:
        """Test retryable error detection for ModelError."""
        retryable = ModelError("test", is_retryable=True)
        not_retryable = ModelError("test", is_retryable=False)

        assert is_retryable_error(retryable) is True
        assert is_retryable_error(not_retryable) is False

    def test_is_retryable_error_rate_limit(self) -> None:
        """Test that rate limit errors are always retryable."""
        error = RateLimitError("rate limit")

        assert is_retryable_error(error) is True

    @pytest.mark.parametrize(
        "message,expected",
        [
            ("Connection timeout", True),
            ("Service unavailable", True),
            ("Connection reset", True),
            ("Invalid input", False),
            ("Schema validation failed", False),
        ],
    )
    def test_is_retryable_error_generic(self, message: str, expected: bool) -> None:
        """Test retryable detection for generic exceptions."""
        error = Exception(message)

        assert is_retryable_error(error) is expected


class TestRateLimiter:
    """Tests for rate limiter."""

    @pytest.mark.asyncio
    async def test_acquire_within_limit(self) -> None:
        """Test acquiring within rate limit."""
        limiter = RateLimiter(
            requests_per_minute=60,
            tokens_per_minute=100000,
        )

        # Should not block for first request
        await limiter.acquire(estimated_tokens=1000)

        # Verify internal state updated
        assert limiter._request_tokens < 60
        assert limiter._token_tokens < 100000
