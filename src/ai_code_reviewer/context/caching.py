"""Caching wrapper for ContextFetcher to reduce API calls."""

from typing import Any

import structlog

from ai_code_reviewer.observability.metrics import (
    FILE_CACHE_HITS,
    FILE_CACHE_MISSES,
)
from ai_code_reviewer.platforms.base import ContextFetcher
from ai_code_reviewer.schemas.mr import MergeRequest, MRChanges
from ai_code_reviewer.storage.cache import (
    FileCache,
    make_cache_key,
)

logger = structlog.get_logger(__name__)

# Max length for ref in log messages
_REF_LOG_LENGTH = 8


def _truncate_ref(ref: str, max_length: int = _REF_LOG_LENGTH) -> str:
    """Safely truncate a git ref for logging."""
    if len(ref) <= max_length:
        return ref
    return ref[:max_length]


class CachingContextFetcher:
    """Context fetcher wrapper that adds two-level caching.

    L1: In-memory session cache (per-request, fast)
    L2: Redis cache (persistent, shared across workers)

    Implements the ContextFetcher protocol via delegation pattern.
    """

    def __init__(
        self,
        delegate: ContextFetcher,
        cache: FileCache,
        session_cache: dict[str, str] | None = None,
    ) -> None:
        """Initialize caching context fetcher.

        Args:
            delegate: The underlying context fetcher to delegate to
            cache: L2 cache (typically Redis)
            session_cache: L1 in-memory cache for current request (optional)
        """
        self._delegate = delegate
        self._cache = cache
        self._session_cache = session_cache if session_cache is not None else {}
        self._logger = logger.bind(component="CachingContextFetcher")

    async def get_merge_request(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MergeRequest:
        """Get merge request details (not cached - changes frequently)."""
        return await self._delegate.get_merge_request(project_id, mr_iid)

    async def get_merge_request_changes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MRChanges:
        """Get merge request changes (not cached - changes frequently)."""
        return await self._delegate.get_merge_request_changes(project_id, mr_iid)

    async def get_file_content(
        self,
        project_id: int,
        file_path: str,
        ref: str,
    ) -> str:
        """Get file content with two-level caching.

        1. Check L1 (session cache) - instant
        2. Check L2 (Redis cache) - fast
        3. Fetch from platform API - slow
        """
        cache_key = make_cache_key(project_id, file_path, ref)
        ref_short = _truncate_ref(ref)

        # L1: Check session cache
        if cache_key in self._session_cache:
            self._logger.debug("L1 cache hit", file=file_path, ref=ref_short)
            FILE_CACHE_HITS.labels(level="l1").inc()
            return self._session_cache[cache_key]

        # L2: Check Redis cache
        cached_content = await self._cache.get(cache_key)
        if cached_content is not None:
            self._logger.debug("L2 cache hit", file=file_path, ref=ref_short)
            FILE_CACHE_HITS.labels(level="l2").inc()
            self._session_cache[cache_key] = cached_content
            return cached_content

        # Cache miss - fetch from platform
        self._logger.debug("Cache miss, fetching from platform", file=file_path, ref=ref_short)
        FILE_CACHE_MISSES.labels(level="all").inc()

        content = await self._delegate.get_file_content(project_id, file_path, ref)

        # Delegate TTL determination to the cache implementation
        ttl = self._cache.get_ttl_for_ref(ref)

        # Populate both caches
        self._session_cache[cache_key] = content
        await self._cache.set(cache_key, content, ttl=ttl)

        return content

    async def get_repository_tree(
        self,
        project_id: int,
        ref: str,
        path: str = "",
        recursive: bool = False,
    ) -> list[dict[str, Any]]:
        """Get repository tree (not cached - may change)."""
        return await self._delegate.get_repository_tree(project_id, ref, path, recursive)

    def clear_session_cache(self) -> None:
        """Clear the L1 session cache."""
        self._session_cache.clear()


def create_caching_context_fetcher(
    delegate: ContextFetcher,
    cache: FileCache,
    session_cache: dict[str, str] | None = None,
) -> CachingContextFetcher:
    """Factory function to create a caching context fetcher.

    Args:
        delegate: The underlying context fetcher
        cache: L2 cache implementation
        session_cache: Optional L1 cache (created if not provided)

    Returns:
        Configured caching context fetcher
    """
    return CachingContextFetcher(
        delegate=delegate,
        cache=cache,
        session_cache=session_cache,
    )
