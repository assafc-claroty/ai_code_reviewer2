"""Retry logic and rate limiting for LLM clients."""

import asyncio
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any, TypeVar

import structlog
from tenacity import (
    AsyncRetrying,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from ai_code_reviewer.llm.base import ModelError, RateLimitError

logger = structlog.get_logger(__name__)

T = TypeVar("T")


def is_retryable_error(error: BaseException) -> bool:
    """Check if an error should trigger a retry."""
    if isinstance(error, ModelError):
        return error.is_retryable
    if isinstance(error, RateLimitError):
        return True
    # Retry on common transient errors
    error_str = str(error).lower()
    return any(
        keyword in error_str
        for keyword in ["timeout", "unavailable", "connection", "reset", "temporary"]
    )


def with_retry(
    max_attempts: int = 3,
    min_wait_seconds: float = 1.0,
    max_wait_seconds: float = 60.0,
    multiplier: float = 2.0,
) -> Callable[[Callable[..., Awaitable[T]]], Callable[..., Awaitable[T]]]:
    """Decorator to add retry logic to async functions.

    Args:
        max_attempts: Maximum number of retry attempts
        min_wait_seconds: Minimum wait time between retries
        max_wait_seconds: Maximum wait time between retries
        multiplier: Exponential backoff multiplier

    Returns:
        Decorated function with retry logic
    """

    def decorator(func: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
        @wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> T:
            log = logger.bind(function=func.__name__)

            async for attempt in AsyncRetrying(
                retry=retry_if_exception(is_retryable_error),
                stop=stop_after_attempt(max_attempts),
                wait=wait_exponential(
                    multiplier=multiplier,
                    min=min_wait_seconds,
                    max=max_wait_seconds,
                ),
                reraise=True,
            ):
                with attempt:
                    try:
                        return await func(*args, **kwargs)
                    except Exception as e:
                        attempt_num = attempt.retry_state.attempt_number
                        if is_retryable_error(e) and attempt_num < max_attempts:
                            log.warning(
                                "Retrying after error",
                                attempt=attempt_num,
                                max_attempts=max_attempts,
                                error=str(e),
                                error_type=type(e).__name__,
                            )
                        raise

            # This shouldn't be reached, but type checker needs it
            raise RuntimeError("Retry logic failed unexpectedly")

        return wrapper

    return decorator


class RateLimiter:
    """Token bucket rate limiter for API calls."""

    def __init__(
        self,
        requests_per_minute: int = 60,
        tokens_per_minute: int = 100000,
    ) -> None:
        """Initialize rate limiter.

        Args:
            requests_per_minute: Maximum requests per minute
            tokens_per_minute: Maximum tokens per minute
        """
        self._requests_per_minute = requests_per_minute
        self._tokens_per_minute = tokens_per_minute
        self._request_tokens = float(requests_per_minute)
        self._token_tokens = float(tokens_per_minute)
        self._last_update = asyncio.get_event_loop().time()
        self._lock = asyncio.Lock()

    async def acquire(self, estimated_tokens: int = 1000) -> None:
        """Wait until rate limit allows the request.

        Args:
            estimated_tokens: Estimated tokens for the request
        """
        async with self._lock:
            await self._refill()

            # Wait for request bucket
            while self._request_tokens < 1:
                wait_time = 60.0 / self._requests_per_minute
                await asyncio.sleep(wait_time)
                await self._refill()

            # Wait for token bucket
            while self._token_tokens < estimated_tokens:
                wait_time = 60.0 * estimated_tokens / self._tokens_per_minute
                await asyncio.sleep(min(wait_time, 1.0))
                await self._refill()

            # Consume tokens
            self._request_tokens -= 1
            self._token_tokens -= estimated_tokens

    async def _refill(self) -> None:
        """Refill token buckets based on elapsed time."""
        now = asyncio.get_event_loop().time()
        elapsed = now - self._last_update
        self._last_update = now

        # Add tokens based on elapsed time
        self._request_tokens = min(
            float(self._requests_per_minute),
            self._request_tokens + elapsed * self._requests_per_minute / 60.0,
        )
        self._token_tokens = min(
            float(self._tokens_per_minute),
            self._token_tokens + elapsed * self._tokens_per_minute / 60.0,
        )


class RetryableModelClient:
    """Wrapper that adds retry logic to a ModelClient."""

    def __init__(
        self,
        client: Any,  # ModelClient, but avoiding circular import
        max_retries: int = 3,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        """Initialize retryable client wrapper.

        Args:
            client: The underlying model client
            max_retries: Maximum retry attempts
            rate_limiter: Optional rate limiter
        """
        self._client = client
        self._max_retries = max_retries
        self._rate_limiter = rate_limiter or RateLimiter()

    @property
    def model_name(self) -> str:
        """Get the model name."""
        return str(self._client.model_name)

    async def generate(self, *args: Any, **kwargs: Any) -> Any:
        """Generate with retry logic."""
        await self._rate_limiter.acquire()

        @with_retry(max_attempts=self._max_retries)
        async def _generate() -> Any:
            return await self._client.generate(*args, **kwargs)

        return await _generate()

    async def generate_text(self, *args: Any, **kwargs: Any) -> Any:
        """Generate text with retry logic."""
        await self._rate_limiter.acquire()

        @with_retry(max_attempts=self._max_retries)
        async def _generate() -> Any:
            return await self._client.generate_text(*args, **kwargs)

        return await _generate()

    async def count_tokens(self, text: str) -> int:
        """Count tokens (no rate limiting needed)."""
        return int(await self._client.count_tokens(text))

    async def close(self) -> None:
        """Close the underlying client."""
        await self._client.close()

    async def __aenter__(self) -> "RetryableModelClient":
        """Async context manager entry."""
        return self

    async def __aexit__(self, *args: Any) -> None:
        """Async context manager exit."""
        await self.close()
