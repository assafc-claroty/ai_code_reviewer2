"""File content caching for reducing API calls."""

import hashlib
import re
from typing import Protocol

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = structlog.get_logger(__name__)

# Default TTL values for file caching
DEFAULT_TTL_SHA = 86400  # 24 hours for SHA-based refs (immutable)
DEFAULT_TTL_BRANCH = 3600  # 1 hour for branch-based refs (may change)

# Regex to detect if a ref looks like a SHA (40 hex chars)
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)


def is_sha_ref(ref: str) -> bool:
    """Check if a ref looks like a git SHA."""
    return bool(SHA_PATTERN.match(ref))


def make_cache_key(project_id: int, file_path: str, ref: str) -> str:
    """Create a cache key for file content.

    Uses SHA256 hash of file path to handle special characters and ensure
    consistent key length.
    """
    path_hash = hashlib.sha256(file_path.encode()).hexdigest()[:16]
    return f"file:{project_id}:{ref}:{path_hash}"


class FileCache(Protocol):
    """Protocol for file content caching."""

    async def get(self, key: str) -> str | None:
        """Get cached content by key."""
        ...

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        """Set cached content with optional TTL in seconds."""
        ...

    def get_ttl_for_ref(self, ref: str) -> int:
        """Get appropriate TTL based on ref type (SHA vs branch)."""
        ...

    async def close(self) -> None:
        """Clean up resources."""
        ...


class RedisFileCache:
    """Redis-based file content cache."""

    def __init__(
        self,
        redis: Redis,  # type: ignore[type-arg]
        default_ttl_sha: int = DEFAULT_TTL_SHA,
        default_ttl_branch: int = DEFAULT_TTL_BRANCH,
    ) -> None:
        """Initialize Redis cache.

        Args:
            redis: Redis client instance
            default_ttl_sha: Default TTL for SHA-based refs (24 hours)
            default_ttl_branch: Default TTL for branch-based refs (1 hour)
        """
        self._redis = redis
        self._default_ttl_sha = default_ttl_sha
        self._default_ttl_branch = default_ttl_branch
        self._logger = logger.bind(component="RedisFileCache")

    async def get(self, key: str) -> str | None:
        """Get cached content by key."""
        try:
            value = await self._redis.get(key)
            if value is not None:
                self._logger.debug("Cache hit", key=key)
                return value.decode("utf-8") if isinstance(value, bytes) else value
            self._logger.debug("Cache miss", key=key)
            return None
        except RedisError as e:
            self._logger.warning("Cache get failed", key=key, error=str(e))
            return None

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        """Set cached content with optional TTL."""
        try:
            if ttl is not None:
                await self._redis.setex(key, ttl, value)
            else:
                await self._redis.set(key, value)
            self._logger.debug("Cache set", key=key, ttl=ttl)
        except RedisError as e:
            self._logger.warning("Cache set failed", key=key, error=str(e))

    def get_ttl_for_ref(self, ref: str) -> int:
        """Get appropriate TTL based on ref type."""
        if is_sha_ref(ref):
            return self._default_ttl_sha
        return self._default_ttl_branch

    async def close(self) -> None:
        """Close Redis connection."""
        await self._redis.aclose()  # type: ignore[attr-defined]


class InMemoryFileCache:
    """Simple in-memory cache for testing and single-request scenarios."""

    def __init__(
        self,
        default_ttl_sha: int = DEFAULT_TTL_SHA,
        default_ttl_branch: int = DEFAULT_TTL_BRANCH,
    ) -> None:
        self._cache: dict[str, str] = {}
        self._default_ttl_sha = default_ttl_sha
        self._default_ttl_branch = default_ttl_branch
        self._logger = logger.bind(component="InMemoryFileCache")

    async def get(self, key: str) -> str | None:
        """Get cached content by key."""
        value = self._cache.get(key)
        if value is not None:
            self._logger.debug("Cache hit", key=key)
        else:
            self._logger.debug("Cache miss", key=key)
        return value

    async def set(  # pylint: disable=unused-argument
        self,
        key: str,
        value: str,
        ttl: int | None = None,  # noqa: ARG002
    ) -> None:
        """Set cached content (TTL ignored for in-memory)."""
        self._cache[key] = value
        self._logger.debug("Cache set", key=key)

    def get_ttl_for_ref(self, ref: str) -> int:
        """Get appropriate TTL based on ref type."""
        if is_sha_ref(ref):
            return self._default_ttl_sha
        return self._default_ttl_branch

    async def close(self) -> None:
        """Clear cache."""
        self._cache.clear()


class NullFileCache:
    """No-op cache for when caching is disabled."""

    def __init__(
        self,
        default_ttl_sha: int = DEFAULT_TTL_SHA,
        default_ttl_branch: int = DEFAULT_TTL_BRANCH,
    ) -> None:
        self._default_ttl_sha = default_ttl_sha
        self._default_ttl_branch = default_ttl_branch

    async def get(  # pylint: disable=unused-argument
        self,
        key: str,  # noqa: ARG002
    ) -> str | None:
        """Always returns None (cache miss)."""
        return None

    async def set(
        self,
        key: str,
        value: str,
        ttl: int | None = None,
    ) -> None:
        """No-op."""

    def get_ttl_for_ref(self, ref: str) -> int:
        """Get appropriate TTL based on ref type."""
        if is_sha_ref(ref):
            return self._default_ttl_sha
        return self._default_ttl_branch

    async def close(self) -> None:
        """No-op."""
