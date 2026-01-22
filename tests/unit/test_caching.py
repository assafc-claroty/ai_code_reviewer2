"""Tests for file content caching functionality."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from redis.exceptions import RedisError

from ai_code_reviewer.context.caching import CachingContextFetcher
from ai_code_reviewer.storage.cache import (
    DEFAULT_TTL_BRANCH,
    DEFAULT_TTL_SHA,
    InMemoryFileCache,
    NullFileCache,
    RedisFileCache,
    is_sha_ref,
    make_cache_key,
)


class TestCacheKeyHelpers:
    """Tests for cache key helper functions."""

    def test_is_sha_ref_valid_sha(self) -> None:
        """Test that valid SHA refs are detected."""
        assert is_sha_ref("a" * 40) is True
        assert is_sha_ref("1234567890abcdef" * 2 + "12345678") is True
        assert is_sha_ref("ABCDEF1234567890" * 2 + "12345678") is True

    def test_is_sha_ref_invalid_sha(self) -> None:
        """Test that non-SHA refs are rejected."""
        assert is_sha_ref("main") is False
        assert is_sha_ref("feature/auth") is False
        assert is_sha_ref("v1.0.0") is False
        assert is_sha_ref("a" * 39) is False  # Too short
        assert is_sha_ref("a" * 41) is False  # Too long
        assert is_sha_ref("g" * 40) is False  # Invalid hex

    def test_make_cache_key_format(self) -> None:
        """Test cache key format."""
        key = make_cache_key(123, "src/main.py", "abc123def")
        assert key.startswith("file:123:")
        assert "abc123def" in key

    def test_make_cache_key_consistent(self) -> None:
        """Test that same inputs produce same key."""
        key1 = make_cache_key(123, "src/main.py", "abc123")
        key2 = make_cache_key(123, "src/main.py", "abc123")
        assert key1 == key2

    def test_make_cache_key_different_paths(self) -> None:
        """Test that different paths produce different keys."""
        key1 = make_cache_key(123, "src/main.py", "abc123")
        key2 = make_cache_key(123, "src/other.py", "abc123")
        assert key1 != key2

    def test_make_cache_key_special_characters(self) -> None:
        """Test cache key with special characters in path."""
        key = make_cache_key(123, "src/[test]/file (1).py", "abc123")
        assert key.startswith("file:123:")
        assert "abc123" in key


class TestInMemoryFileCache:
    """Tests for InMemoryFileCache."""

    @pytest.fixture
    def cache(self) -> InMemoryFileCache:
        return InMemoryFileCache()

    async def test_get_miss(self, cache: InMemoryFileCache) -> None:
        """Test cache miss returns None."""
        result = await cache.get("nonexistent")
        assert result is None

    async def test_set_and_get(self, cache: InMemoryFileCache) -> None:
        """Test basic set and get."""
        await cache.set("key1", "value1")
        result = await cache.get("key1")
        assert result == "value1"

    async def test_set_with_ttl_ignored(self, cache: InMemoryFileCache) -> None:
        """Test that TTL is accepted but ignored for in-memory cache."""
        await cache.set("key1", "value1", ttl=60)
        result = await cache.get("key1")
        assert result == "value1"

    async def test_close_clears_cache(self, cache: InMemoryFileCache) -> None:
        """Test that close clears the cache."""
        await cache.set("key1", "value1")
        await cache.close()
        result = await cache.get("key1")
        assert result is None

    def test_get_ttl_for_sha_ref(self, cache: InMemoryFileCache) -> None:
        """Test TTL selection for SHA refs."""
        ttl = cache.get_ttl_for_ref("a" * 40)
        assert ttl == DEFAULT_TTL_SHA

    def test_get_ttl_for_branch_ref(self, cache: InMemoryFileCache) -> None:
        """Test TTL selection for branch refs."""
        ttl = cache.get_ttl_for_ref("main")
        assert ttl == DEFAULT_TTL_BRANCH

    def test_get_ttl_for_ref_custom_values(self) -> None:
        """Test TTL with custom default values."""
        cache = InMemoryFileCache(default_ttl_sha=1000, default_ttl_branch=100)
        assert cache.get_ttl_for_ref("a" * 40) == 1000
        assert cache.get_ttl_for_ref("main") == 100


class TestNullFileCache:
    """Tests for NullFileCache."""

    @pytest.fixture
    def cache(self) -> NullFileCache:
        return NullFileCache()

    async def test_get_always_none(self, cache: NullFileCache) -> None:
        """Test that get always returns None."""
        result = await cache.get("any_key")
        assert result is None

    async def test_set_noop(self, cache: NullFileCache) -> None:
        """Test that set is a no-op."""
        await cache.set("key", "value")
        result = await cache.get("key")
        assert result is None

    async def test_close_noop(self, cache: NullFileCache) -> None:
        """Test that close is a no-op."""
        await cache.close()  # Should not raise

    def test_get_ttl_for_sha_ref(self, cache: NullFileCache) -> None:
        """Test TTL selection for SHA refs."""
        ttl = cache.get_ttl_for_ref("a" * 40)
        assert ttl == DEFAULT_TTL_SHA

    def test_get_ttl_for_branch_ref(self, cache: NullFileCache) -> None:
        """Test TTL selection for branch refs."""
        ttl = cache.get_ttl_for_ref("main")
        assert ttl == DEFAULT_TTL_BRANCH

    def test_get_ttl_for_ref_custom_values(self) -> None:
        """Test TTL with custom default values."""
        cache = NullFileCache(default_ttl_sha=1000, default_ttl_branch=100)
        assert cache.get_ttl_for_ref("a" * 40) == 1000
        assert cache.get_ttl_for_ref("main") == 100


class TestRedisFileCache:
    """Tests for RedisFileCache."""

    @pytest.fixture
    def mock_redis(self) -> AsyncMock:
        redis = AsyncMock()
        redis.get = AsyncMock(return_value=None)
        redis.set = AsyncMock()
        redis.setex = AsyncMock()
        redis.aclose = AsyncMock()
        return redis

    @pytest.fixture
    def cache(self, mock_redis: AsyncMock) -> RedisFileCache:
        return RedisFileCache(
            redis=mock_redis,
            default_ttl_sha=86400,
            default_ttl_branch=3600,
        )

    async def test_get_miss(self, cache: RedisFileCache, mock_redis: AsyncMock) -> None:
        """Test cache miss."""
        mock_redis.get.return_value = None
        result = await cache.get("key1")
        assert result is None
        mock_redis.get.assert_called_once_with("key1")

    async def test_get_hit_bytes(self, cache: RedisFileCache, mock_redis: AsyncMock) -> None:
        """Test cache hit with bytes response."""
        mock_redis.get.return_value = b"cached content"
        result = await cache.get("key1")
        assert result == "cached content"

    async def test_get_hit_string(self, cache: RedisFileCache, mock_redis: AsyncMock) -> None:
        """Test cache hit with string response."""
        mock_redis.get.return_value = "cached content"
        result = await cache.get("key1")
        assert result == "cached content"

    async def test_get_error_returns_none(
        self, cache: RedisFileCache, mock_redis: AsyncMock
    ) -> None:
        """Test that Redis errors return None gracefully."""
        mock_redis.get.side_effect = RedisError("Connection error")
        result = await cache.get("key1")
        assert result is None

    async def test_set_without_ttl(self, cache: RedisFileCache, mock_redis: AsyncMock) -> None:
        """Test set without TTL."""
        await cache.set("key1", "value1")
        mock_redis.set.assert_called_once_with("key1", "value1")

    async def test_set_with_ttl(self, cache: RedisFileCache, mock_redis: AsyncMock) -> None:
        """Test set with TTL uses setex."""
        await cache.set("key1", "value1", ttl=3600)
        mock_redis.setex.assert_called_once_with("key1", 3600, "value1")

    async def test_set_error_graceful(self, cache: RedisFileCache, mock_redis: AsyncMock) -> None:
        """Test that Redis set errors are handled gracefully."""
        mock_redis.set.side_effect = RedisError("Connection error")
        await cache.set("key1", "value1")  # Should not raise

    def test_get_ttl_for_sha_ref(self, cache: RedisFileCache) -> None:
        """Test TTL selection for SHA refs."""
        ttl = cache.get_ttl_for_ref("a" * 40)
        assert ttl == DEFAULT_TTL_SHA

    def test_get_ttl_for_branch_ref(self, cache: RedisFileCache) -> None:
        """Test TTL selection for branch refs."""
        ttl = cache.get_ttl_for_ref("main")
        assert ttl == DEFAULT_TTL_BRANCH

    async def test_close(self, cache: RedisFileCache, mock_redis: AsyncMock) -> None:
        """Test close calls redis aclose."""
        await cache.close()
        mock_redis.aclose.assert_called_once()


class TestCachingContextFetcher:
    """Tests for CachingContextFetcher."""

    @pytest.fixture
    def mock_delegate(self) -> AsyncMock:
        delegate = AsyncMock()
        delegate.get_merge_request = AsyncMock()
        delegate.get_merge_request_changes = AsyncMock()
        delegate.get_file_content = AsyncMock(return_value="file content from API")
        delegate.get_repository_tree = AsyncMock(return_value=[])
        return delegate

    @pytest.fixture
    def mock_cache(self) -> AsyncMock:
        cache = AsyncMock()
        cache.get = AsyncMock(return_value=None)
        cache.set = AsyncMock()
        cache.get_ttl_for_ref = MagicMock(return_value=DEFAULT_TTL_BRANCH)
        return cache

    @pytest.fixture
    def session_cache(self) -> dict[str, str]:
        return {}

    @pytest.fixture
    def fetcher(
        self,
        mock_delegate: AsyncMock,
        mock_cache: AsyncMock,
        session_cache: dict[str, str],
    ) -> CachingContextFetcher:
        return CachingContextFetcher(
            delegate=mock_delegate,
            cache=mock_cache,
            session_cache=session_cache,
        )

    async def test_get_merge_request_not_cached(
        self, fetcher: CachingContextFetcher, mock_delegate: AsyncMock
    ) -> None:
        """Test that get_merge_request delegates directly."""
        mock_delegate.get_merge_request.return_value = MagicMock()
        await fetcher.get_merge_request(123, 456)
        mock_delegate.get_merge_request.assert_called_once_with(123, 456)

    async def test_get_merge_request_changes_not_cached(
        self, fetcher: CachingContextFetcher, mock_delegate: AsyncMock
    ) -> None:
        """Test that get_merge_request_changes delegates directly."""
        mock_delegate.get_merge_request_changes.return_value = MagicMock()
        await fetcher.get_merge_request_changes(123, 456)
        mock_delegate.get_merge_request_changes.assert_called_once_with(123, 456)

    async def test_get_repository_tree_not_cached(
        self, fetcher: CachingContextFetcher, mock_delegate: AsyncMock
    ) -> None:
        """Test that get_repository_tree delegates directly."""
        await fetcher.get_repository_tree(123, "main", "", False)
        mock_delegate.get_repository_tree.assert_called_once_with(123, "main", "", False)

    @patch("ai_code_reviewer.context.caching.FILE_CACHE_HITS")
    async def test_get_file_content_l1_hit(
        self,
        mock_metrics: MagicMock,
        fetcher: CachingContextFetcher,
        mock_delegate: AsyncMock,
        mock_cache: AsyncMock,
        session_cache: dict[str, str],
    ) -> None:
        """Test L1 (session) cache hit."""
        cache_key = make_cache_key(123, "src/main.py", "abc123")
        session_cache[cache_key] = "cached in session"

        result = await fetcher.get_file_content(123, "src/main.py", "abc123")

        assert result == "cached in session"
        mock_delegate.get_file_content.assert_not_called()
        mock_cache.get.assert_not_called()
        mock_metrics.labels.assert_called_with(level="l1")

    @patch("ai_code_reviewer.context.caching.FILE_CACHE_HITS")
    async def test_get_file_content_l2_hit(
        self,
        mock_metrics: MagicMock,
        fetcher: CachingContextFetcher,
        mock_delegate: AsyncMock,
        mock_cache: AsyncMock,
        session_cache: dict[str, str],
    ) -> None:
        """Test L2 (Redis) cache hit."""
        mock_cache.get.return_value = "cached in redis"

        result = await fetcher.get_file_content(123, "src/main.py", "abc123")

        assert result == "cached in redis"
        mock_delegate.get_file_content.assert_not_called()
        mock_cache.get.assert_called_once()
        mock_metrics.labels.assert_called_with(level="l2")
        # Verify it was also stored in session cache
        cache_key = make_cache_key(123, "src/main.py", "abc123")
        assert session_cache[cache_key] == "cached in redis"

    @patch("ai_code_reviewer.context.caching.FILE_CACHE_MISSES")
    async def test_get_file_content_cache_miss(
        self,
        mock_metrics: MagicMock,
        fetcher: CachingContextFetcher,
        mock_delegate: AsyncMock,
        mock_cache: AsyncMock,
        session_cache: dict[str, str],
    ) -> None:
        """Test cache miss fetches from delegate."""
        mock_cache.get.return_value = None
        mock_delegate.get_file_content.return_value = "fresh content"

        result = await fetcher.get_file_content(123, "src/main.py", "abc123")

        assert result == "fresh content"
        mock_delegate.get_file_content.assert_called_once_with(123, "src/main.py", "abc123")
        mock_cache.set.assert_called_once()
        mock_metrics.labels.assert_called_with(level="all")
        # Verify it was stored in session cache
        cache_key = make_cache_key(123, "src/main.py", "abc123")
        assert session_cache[cache_key] == "fresh content"

    async def test_get_file_content_sets_correct_ttl_for_sha(
        self,
        mock_delegate: AsyncMock,
        mock_cache: AsyncMock,
    ) -> None:
        """Test that SHA refs get longer TTL via cache.get_ttl_for_ref."""
        sha_ref = "a" * 40
        mock_cache.get.return_value = None
        mock_cache.get_ttl_for_ref.return_value = DEFAULT_TTL_SHA
        mock_delegate.get_file_content.return_value = "content"

        fetcher = CachingContextFetcher(
            delegate=mock_delegate,
            cache=mock_cache,
            session_cache={},
        )

        with patch("ai_code_reviewer.context.caching.FILE_CACHE_MISSES"):
            await fetcher.get_file_content(123, "src/main.py", sha_ref)

        # Verify get_ttl_for_ref was called with the ref
        mock_cache.get_ttl_for_ref.assert_called_once_with(sha_ref)
        # Check that set was called with the TTL from get_ttl_for_ref
        call_args = mock_cache.set.call_args
        assert call_args.kwargs.get("ttl") == DEFAULT_TTL_SHA

    async def test_get_file_content_sets_correct_ttl_for_branch(
        self,
        mock_delegate: AsyncMock,
        mock_cache: AsyncMock,
    ) -> None:
        """Test that branch refs get shorter TTL via cache.get_ttl_for_ref."""
        branch_ref = "main"
        mock_cache.get.return_value = None
        mock_cache.get_ttl_for_ref.return_value = DEFAULT_TTL_BRANCH
        mock_delegate.get_file_content.return_value = "content"

        fetcher = CachingContextFetcher(
            delegate=mock_delegate,
            cache=mock_cache,
            session_cache={},
        )

        with patch("ai_code_reviewer.context.caching.FILE_CACHE_MISSES"):
            await fetcher.get_file_content(123, "src/main.py", branch_ref)

        # Verify get_ttl_for_ref was called with the ref
        mock_cache.get_ttl_for_ref.assert_called_once_with(branch_ref)
        # Check that set was called with the TTL from get_ttl_for_ref
        call_args = mock_cache.set.call_args
        assert call_args.kwargs.get("ttl") == DEFAULT_TTL_BRANCH

    async def test_clear_session_cache(
        self,
        fetcher: CachingContextFetcher,
        session_cache: dict[str, str],
    ) -> None:
        """Test clearing session cache."""
        session_cache["key1"] = "value1"
        session_cache["key2"] = "value2"

        fetcher.clear_session_cache()

        assert len(session_cache) == 0


class TestCachingIntegration:
    """Integration tests for caching flow."""

    async def test_full_caching_flow_with_in_memory_cache(self) -> None:
        """Test full flow with in-memory cache implementation."""
        mock_delegate = AsyncMock()
        mock_delegate.get_file_content = AsyncMock(return_value="file content")

        cache = InMemoryFileCache()
        session_cache: dict[str, str] = {}

        fetcher = CachingContextFetcher(
            delegate=mock_delegate,
            cache=cache,
            session_cache=session_cache,
        )

        # First call - should fetch from delegate
        with patch("ai_code_reviewer.context.caching.FILE_CACHE_MISSES"):
            result1 = await fetcher.get_file_content(123, "src/main.py", "abc123")
        assert result1 == "file content"
        assert mock_delegate.get_file_content.call_count == 1

        # Second call - should hit L1 cache
        with patch("ai_code_reviewer.context.caching.FILE_CACHE_HITS"):
            result2 = await fetcher.get_file_content(123, "src/main.py", "abc123")
        assert result2 == "file content"
        assert mock_delegate.get_file_content.call_count == 1  # No new call

        # Clear session cache, should hit L2
        fetcher.clear_session_cache()
        with patch("ai_code_reviewer.context.caching.FILE_CACHE_HITS"):
            result3 = await fetcher.get_file_content(123, "src/main.py", "abc123")
        assert result3 == "file content"
        assert mock_delegate.get_file_content.call_count == 1  # Still no new call

    async def test_different_files_cached_separately(self) -> None:
        """Test that different files are cached with different keys."""
        mock_delegate = AsyncMock()
        mock_delegate.get_file_content = AsyncMock(side_effect=["content1", "content2"])

        cache = InMemoryFileCache()
        session_cache: dict[str, str] = {}

        fetcher = CachingContextFetcher(
            delegate=mock_delegate,
            cache=cache,
            session_cache=session_cache,
        )

        with patch("ai_code_reviewer.context.caching.FILE_CACHE_MISSES"):
            result1 = await fetcher.get_file_content(123, "file1.py", "abc123")
            result2 = await fetcher.get_file_content(123, "file2.py", "abc123")

        assert result1 == "content1"
        assert result2 == "content2"
        assert mock_delegate.get_file_content.call_count == 2
