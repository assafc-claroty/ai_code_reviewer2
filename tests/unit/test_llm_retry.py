"""Tests for LLM retry logic module."""

import asyncio
import time
from unittest.mock import AsyncMock

import pytest

from ai_code_reviewer.llm.base import (
    ModelError,
    RateLimitError,
)
from ai_code_reviewer.llm.retry import (
    RateLimiter,
    RetryableModelClient,
    is_retryable_error,
    with_retry,
)


class TestIsRetryableError:
    """Tests for is_retryable_error function."""

    def test_model_error_retryable(self) -> None:
        """Test that retryable ModelError returns True."""
        error = ModelError("Test error", model="test-model", is_retryable=True)
        assert is_retryable_error(error) is True

    def test_model_error_not_retryable(self) -> None:
        """Test that non-retryable ModelError returns False."""
        error = ModelError("Test error", model="test-model", is_retryable=False)
        assert is_retryable_error(error) is False

    def test_rate_limit_error_retryable(self) -> None:
        """Test that RateLimitError is always retryable."""
        error = RateLimitError("Rate limited")
        assert is_retryable_error(error) is True

    def test_timeout_error_retryable(self) -> None:
        """Test that timeout errors are retryable."""
        error = Exception("Connection timeout occurred")
        assert is_retryable_error(error) is True

    def test_unavailable_error_retryable(self) -> None:
        """Test that unavailable errors are retryable."""
        error = Exception("Service unavailable")
        assert is_retryable_error(error) is True

    def test_connection_error_retryable(self) -> None:
        """Test that connection errors are retryable."""
        error = Exception("Connection reset by peer")
        assert is_retryable_error(error) is True

    def test_temporary_error_retryable(self) -> None:
        """Test that temporary errors are retryable."""
        error = Exception("Temporary failure")
        assert is_retryable_error(error) is True

    def test_generic_error_not_retryable(self) -> None:
        """Test that generic errors are not retryable."""
        error = Exception("Invalid input")
        assert is_retryable_error(error) is False

    def test_value_error_not_retryable(self) -> None:
        """Test that ValueError is not retryable."""
        error = ValueError("Invalid parameter")
        assert is_retryable_error(error) is False


class TestWithRetryDecorator:
    """Tests for with_retry decorator."""

    @pytest.mark.asyncio
    async def test_successful_call_no_retry(self) -> None:
        """Test that successful calls don't trigger retries."""
        call_count = 0

        @with_retry(max_attempts=3)
        async def successful_func() -> str:
            nonlocal call_count
            call_count += 1
            return "success"

        result = await successful_func()

        assert result == "success"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retry_on_retryable_error(self) -> None:
        """Test that retryable errors trigger retries."""
        call_count = 0

        @with_retry(max_attempts=3, min_wait_seconds=0.01, max_wait_seconds=0.1)
        async def failing_func() -> str:
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise RateLimitError("Rate limited")
            return "success"

        result = await failing_func()

        assert result == "success"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_max_attempts_exceeded(self) -> None:
        """Test that max attempts limit is respected."""
        call_count = 0

        @with_retry(max_attempts=2, min_wait_seconds=0.01, max_wait_seconds=0.1)
        async def always_failing_func() -> str:
            nonlocal call_count
            call_count += 1
            raise RateLimitError("Rate limited")

        with pytest.raises(RateLimitError):
            await always_failing_func()

        assert call_count == 2

    @pytest.mark.asyncio
    async def test_non_retryable_error_not_retried(self) -> None:
        """Test that non-retryable errors are not retried."""
        call_count = 0

        @with_retry(max_attempts=3)
        async def func_with_non_retryable_error() -> str:
            nonlocal call_count
            call_count += 1
            raise ValueError("Invalid input")

        with pytest.raises(ValueError):
            await func_with_non_retryable_error()

        assert call_count == 1

    @pytest.mark.asyncio
    async def test_exponential_backoff(self) -> None:
        """Test that exponential backoff is applied."""
        call_times = []

        @with_retry(max_attempts=3, min_wait_seconds=0.1, max_wait_seconds=1.0, multiplier=2.0)
        async def failing_func() -> str:
            call_times.append(time.time())
            if len(call_times) < 3:
                raise RateLimitError("Rate limited")
            return "success"

        await failing_func()

        assert len(call_times) == 3
        wait_1 = call_times[1] - call_times[0]
        wait_2 = call_times[2] - call_times[1]

        assert wait_1 >= 0.1
        assert wait_2 >= 0.1

        assert wait_2 >= wait_1 * 0.8, f"Expected wait_2 ({wait_2}) to be >= {wait_1 * 0.8}"


class TestRateLimiter:
    """Tests for RateLimiter class."""

    @pytest.mark.asyncio
    async def test_acquire_within_limit(self) -> None:
        """Test that acquire succeeds when within limits."""
        limiter = RateLimiter(requests_per_minute=60, tokens_per_minute=100000)

        await limiter.acquire(estimated_tokens=1000)

    @pytest.mark.asyncio
    async def test_acquire_multiple_requests(self) -> None:
        """Test acquiring multiple requests in succession."""
        limiter = RateLimiter(requests_per_minute=60, tokens_per_minute=100000)

        await limiter.acquire(estimated_tokens=1000)
        await limiter.acquire(estimated_tokens=1000)
        await limiter.acquire(estimated_tokens=1000)

    @pytest.mark.asyncio
    async def test_rate_limit_blocks_when_exhausted(self) -> None:
        """Test that rate limiter blocks when tokens exhausted."""
        limiter = RateLimiter(requests_per_minute=2, tokens_per_minute=100000)

        await limiter.acquire()
        await limiter.acquire()

        start = time.time()
        await limiter.acquire()
        elapsed = time.time() - start

        assert elapsed >= 0.5

    @pytest.mark.asyncio
    async def test_token_bucket_refills(self) -> None:
        """Test that token buckets refill over time."""
        limiter = RateLimiter(requests_per_minute=60, tokens_per_minute=60000)

        await limiter.acquire(estimated_tokens=50000)

        await asyncio.sleep(1.1)

        await limiter.acquire(estimated_tokens=1000)

    @pytest.mark.asyncio
    async def test_concurrent_acquire(self) -> None:
        """Test concurrent acquire calls."""
        limiter = RateLimiter(requests_per_minute=10, tokens_per_minute=100000)

        async def acquire_task():
            await limiter.acquire(estimated_tokens=1000)

        tasks = [acquire_task() for _ in range(5)]
        await asyncio.gather(*tasks)


class TestRetryableModelClient:
    """Tests for RetryableModelClient wrapper."""

    @pytest.mark.asyncio
    async def test_generate_success(self) -> None:
        """Test successful generate call."""
        from unittest.mock import Mock

        from pydantic import BaseModel

        class TestSchema(BaseModel):
            result: str

        mock_prompt = Mock()
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"
        mock_client.generate.return_value = {"result": "success"}

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        wrapper = RetryableModelClient(mock_client, rate_limiter, max_retries=3)
        result = await wrapper.generate(mock_prompt, TestSchema)

        assert result == {"result": "success"}
        mock_client.generate.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_with_retry(self) -> None:
        """Test generate with retry on failure."""
        from unittest.mock import Mock

        from pydantic import BaseModel

        class TestSchema(BaseModel):
            result: str

        mock_prompt = Mock()
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"
        mock_client.generate.side_effect = [
            RateLimitError("Rate limited"),
            {"result": "success"},
        ]

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        wrapper = RetryableModelClient(mock_client, rate_limiter, max_retries=3)
        result = await wrapper.generate(mock_prompt, TestSchema)

        assert result == {"result": "success"}
        assert mock_client.generate.call_count == 2

    @pytest.mark.asyncio
    async def test_generate_text_success(self) -> None:
        """Test successful generate_text call."""
        from unittest.mock import Mock

        mock_prompt = Mock()
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"
        mock_client.generate_text.return_value = "Generated text"

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        wrapper = RetryableModelClient(mock_client, rate_limiter, max_retries=3)
        result = await wrapper.generate_text(mock_prompt)

        assert result == "Generated text"
        mock_client.generate_text.assert_called_once()

    @pytest.mark.asyncio
    async def test_count_tokens(self) -> None:
        """Test count_tokens call."""
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"
        mock_client.count_tokens.return_value = 42

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        wrapper = RetryableModelClient(mock_client, rate_limiter)
        result = await wrapper.count_tokens("test text")

        assert result == 42
        mock_client.count_tokens.assert_called_once_with("test text")

    @pytest.mark.asyncio
    async def test_model_name_property(self) -> None:
        """Test model_name property."""
        mock_client = AsyncMock()
        mock_client.model_name = "test-model-name"

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        wrapper = RetryableModelClient(mock_client, rate_limiter)

        assert wrapper.model_name == "test-model-name"

    @pytest.mark.asyncio
    async def test_close(self) -> None:
        """Test close method."""
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        wrapper = RetryableModelClient(mock_client, rate_limiter)
        await wrapper.close()

        mock_client.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_context_manager(self) -> None:
        """Test async context manager."""
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        async with RetryableModelClient(mock_client, rate_limiter) as wrapper:
            assert wrapper.model_name == "test-model"

        mock_client.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_rate_limiting_applied(self) -> None:
        """Test that rate limiting is applied before calls."""
        from unittest.mock import Mock

        from pydantic import BaseModel

        class TestSchema(BaseModel):
            result: str

        mock_prompt = Mock()
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"
        mock_client.generate.return_value = {"result": "success"}

        rate_limiter = RateLimiter(requests_per_minute=60, tokens_per_minute=100000)
        wrapper = RetryableModelClient(mock_client, rate_limiter)

        await wrapper.generate(mock_prompt, TestSchema)

        mock_client.generate.assert_called_once()

    @pytest.mark.asyncio
    async def test_max_retries_exceeded_raises_error(self) -> None:
        """Test that exceeding max retries raises the error."""
        from unittest.mock import Mock

        from pydantic import BaseModel

        class TestSchema(BaseModel):
            result: str

        mock_prompt = Mock()
        mock_client = AsyncMock()
        mock_client.model_name = "test-model"
        mock_client.generate.side_effect = RateLimitError("Rate limited")

        rate_limiter = RateLimiter(requests_per_minute=1000, tokens_per_minute=1000000)
        wrapper = RetryableModelClient(mock_client, rate_limiter, max_retries=2)

        with pytest.raises(RateLimitError):
            await wrapper.generate(mock_prompt, TestSchema)

        assert mock_client.generate.call_count == 2
