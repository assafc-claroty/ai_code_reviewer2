"""FastAPI dependencies for dependency injection."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import lru_cache
from typing import Annotated, Protocol

from fastapi import Depends
from redis.asyncio import Redis

from ai_code_reviewer.config import Settings, get_settings
from ai_code_reviewer.context.caching import CachingContextFetcher
from ai_code_reviewer.llm.client import GoogleGenAIClient
from ai_code_reviewer.platforms.base import ContextFetcher
from ai_code_reviewer.platforms.gitlab.client import GitLabClient
from ai_code_reviewer.prompts.store import PromptStore
from ai_code_reviewer.review.scheduler import ReviewScheduler, create_scheduler
from ai_code_reviewer.storage.cache import (
    FileCache,
    NullFileCache,
    RedisFileCache,
)


class AsyncCloseable(Protocol):
    async def close(self) -> None:
        """Close the resource."""
        ...


@asynccontextmanager
async def managed_client[T](client: T) -> AsyncGenerator[T]:
    """Manage client lifecycle with automatic cleanup.

    Args:
        client: Client instance with optional close() method

    Yields:
        The client instance
    """
    try:
        yield client
    finally:
        if hasattr(client, "close") and callable(client.close):
            await client.close()


# Global Redis connection pool (lazy initialization with lock for thread safety)
# pylint: disable=invalid-name,global-statement
_redis_pool: Redis | None = None  # type: ignore[type-arg]
_redis_lock = asyncio.Lock()
# pylint: enable=invalid-name


async def get_redis(config: Settings) -> Redis | None:  # type: ignore[type-arg]
    """Get Redis connection pool (singleton with thread-safe initialization)."""
    global _redis_pool
    if not config.cache_enabled:
        return None

    if _redis_pool is not None:
        return _redis_pool

    async with _redis_lock:
        # Double-check after acquiring lock
        if _redis_pool is None:
            _redis_pool = Redis.from_url(
                config.redis_url,
                decode_responses=False,
            )
    return _redis_pool


async def close_redis_pool() -> None:
    """Close Redis connection pool on shutdown."""
    global _redis_pool
    async with _redis_lock:
        if _redis_pool is not None:
            await _redis_pool.aclose()  # type: ignore[attr-defined]
            _redis_pool = None


def reset_redis_pool() -> None:
    """Reset Redis pool state for testing. Not thread-safe - use only in tests."""
    global _redis_pool
    _redis_pool = None


# pylint: enable=global-statement


def get_config() -> Settings:
    """Get application configuration."""
    return get_settings()


ConfigDep = Annotated[Settings, Depends(get_config)]


async def get_file_cache(
    config: ConfigDep,
) -> AsyncGenerator[FileCache]:
    """Get file cache based on configuration."""
    if not config.cache_enabled:
        yield NullFileCache()
        return

    redis = await get_redis(config)
    if redis is None:
        yield NullFileCache()
        return

    cache = RedisFileCache(
        redis=redis,
        default_ttl_sha=config.cache_file_ttl_sha,
        default_ttl_branch=config.cache_file_ttl_branch,
    )
    yield cache


FileCacheDep = Annotated[FileCache, Depends(get_file_cache)]


async def get_gitlab_client(
    config: ConfigDep,
) -> AsyncGenerator[GitLabClient]:
    """Get GitLab API client."""
    if config.gitlab_token is None:
        raise ValueError("GITLAB_TOKEN not configured")

    client = GitLabClient(
        base_url=config.gitlab_url,
        token=config.gitlab_token.get_secret_value(),
    )
    async with managed_client(client) as managed:
        yield managed


GitLabClientDep = Annotated[GitLabClient, Depends(get_gitlab_client)]


async def get_context_fetcher(
    gitlab_client: GitLabClientDep,
    file_cache: FileCacheDep,
) -> ContextFetcher:
    """Get context fetcher with caching wrapper."""
    session_cache: dict[str, str] = {}
    return CachingContextFetcher(
        delegate=gitlab_client,
        cache=file_cache,
        session_cache=session_cache,
    )


ContextFetcherDep = Annotated[ContextFetcher, Depends(get_context_fetcher)]


async def get_model_client(
    config: ConfigDep,
) -> AsyncGenerator[GoogleGenAIClient]:
    """Get LLM model client."""
    if config.gemini_api_key is None:
        raise ValueError("GEMINI_API_KEY not configured")

    client = GoogleGenAIClient(
        model_name=config.gemini_model,
        api_key=config.gemini_api_key.get_secret_value(),
    )
    async with managed_client(client) as managed:
        yield managed


ModelClientDep = Annotated[GoogleGenAIClient, Depends(get_model_client)]


@lru_cache
def get_prompt_store(prompts_dir: str) -> PromptStore:
    """Get prompt store (cached by prompts_dir path)."""
    from pathlib import Path

    store = PromptStore(Path(prompts_dir))
    store.load_all()
    return store


def get_prompt_store_dep(config: ConfigDep) -> PromptStore:
    """Dependency for prompt store."""
    return get_prompt_store(str(config.prompts_dir))


PromptStoreDep = Annotated[PromptStore, Depends(get_prompt_store_dep)]


def get_review_scheduler() -> ReviewScheduler:
    """Get review scheduler.

    Returns:
        Configured review scheduler
    """
    return create_scheduler()


ReviewSchedulerDep = Annotated[ReviewScheduler, Depends(get_review_scheduler)]
