"""Tests for API dependencies."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import SecretStr

from ai_code_reviewer.api.dependencies import (
    close_redis_pool,
    get_config,
    get_context_fetcher,
    get_file_cache,
    get_gitlab_client,
    get_model_client,
    get_prompt_store,
    get_redis,
    managed_client,
    reset_redis_pool,
)
from ai_code_reviewer.config import Settings


class TestManagedClient:
    @pytest.mark.asyncio
    async def test_managed_client_yields_client(self) -> None:
        client = MagicMock()
        client.close = AsyncMock()

        async with managed_client(client) as managed:
            assert managed is client

    @pytest.mark.asyncio
    async def test_managed_client_calls_close_on_exit(self) -> None:
        client = MagicMock()
        client.close = AsyncMock()

        async with managed_client(client):
            pass

        client.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_managed_client_without_close_method(self) -> None:
        client = MagicMock(spec=[])

        async with managed_client(client) as managed:
            assert managed is client

    @pytest.mark.asyncio
    async def test_managed_client_with_exception(self) -> None:
        client = MagicMock()
        client.close = AsyncMock()

        with pytest.raises(ValueError):
            async with managed_client(client):
                raise ValueError("Test error")

        client.close.assert_called_once()


class TestGetConfig:
    def test_get_config_returns_settings(self) -> None:
        config = get_config()

        assert isinstance(config, Settings)

    def test_get_config_returns_same_instance(self) -> None:
        config1 = get_config()
        config2 = get_config()

        assert config1 is config2


class TestGetRedis:
    @pytest.mark.asyncio
    async def test_get_redis_returns_none_when_cache_disabled(self) -> None:
        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            cache_enabled=False,
        )

        redis = await get_redis(config)

        assert redis is None

    @pytest.mark.asyncio
    async def test_get_redis_creates_connection_when_enabled(self) -> None:
        reset_redis_pool()

        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            cache_enabled=True,
            redis_url="redis://localhost:6379/1",
        )

        with patch("ai_code_reviewer.api.dependencies.Redis") as mock_redis:
            mock_redis.from_url.return_value = AsyncMock()

            redis = await get_redis(config)

            assert redis is not None
            mock_redis.from_url.assert_called_once_with(
                config.redis_url,
                decode_responses=False,
            )

        reset_redis_pool()

    @pytest.mark.asyncio
    async def test_get_redis_reuses_existing_pool(self) -> None:
        reset_redis_pool()

        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            cache_enabled=True,
        )

        with patch("ai_code_reviewer.api.dependencies.Redis") as mock_redis:
            mock_instance = AsyncMock()
            mock_redis.from_url.return_value = mock_instance

            redis1 = await get_redis(config)
            redis2 = await get_redis(config)

            assert redis1 is redis2
            mock_redis.from_url.assert_called_once()

        reset_redis_pool()


class TestCloseRedisPool:
    @pytest.mark.asyncio
    async def test_close_redis_pool_closes_connection(self) -> None:
        reset_redis_pool()

        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            cache_enabled=True,
        )

        with patch("ai_code_reviewer.api.dependencies.Redis") as mock_redis:
            mock_instance = AsyncMock()
            mock_redis.from_url.return_value = mock_instance

            await get_redis(config)
            await close_redis_pool()

            mock_instance.aclose.assert_called_once()

        reset_redis_pool()

    @pytest.mark.asyncio
    async def test_close_redis_pool_when_no_pool_exists(self) -> None:
        reset_redis_pool()

        await close_redis_pool()


class TestGetFileCache:
    @pytest.mark.asyncio
    async def test_get_file_cache_returns_null_cache_when_disabled(self) -> None:
        from ai_code_reviewer.storage.cache import NullFileCache

        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            cache_enabled=False,
        )

        async for cache in get_file_cache(config):
            assert isinstance(cache, NullFileCache)

    @pytest.mark.asyncio
    async def test_get_file_cache_returns_redis_cache_when_enabled(self) -> None:
        from ai_code_reviewer.storage.cache import RedisFileCache

        reset_redis_pool()

        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test"),
            cache_enabled=True,
        )

        with patch("ai_code_reviewer.api.dependencies.Redis") as mock_redis:
            mock_redis.from_url.return_value = AsyncMock()

            async for cache in get_file_cache(config):
                assert isinstance(cache, RedisFileCache)

        reset_redis_pool()


class TestGetGitLabClient:
    @pytest.mark.asyncio
    async def test_get_gitlab_client_raises_error_when_token_not_configured(self) -> None:
        config = Settings(
            gitlab_token=None,
            gemini_api_key=SecretStr("test"),
        )

        with pytest.raises(ValueError, match="GITLAB_TOKEN not configured"):
            async for _ in get_gitlab_client(config):
                pass

    @pytest.mark.asyncio
    async def test_get_gitlab_client_creates_client_with_token(self) -> None:
        config = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test"),
            gitlab_url="https://gitlab.example.com",
        )

        async for client in get_gitlab_client(config):
            assert client is not None
            break

    @pytest.mark.asyncio
    async def test_get_gitlab_client_closes_client_on_exit(self) -> None:
        config = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test"),
        )

        with patch("ai_code_reviewer.api.dependencies.GitLabClient") as mock_client_class:
            mock_instance = MagicMock()
            mock_instance.close = AsyncMock()
            mock_client_class.return_value = mock_instance

            async for _client in get_gitlab_client(config):
                pass

            mock_instance.close.assert_called_once()


class TestGetModelClient:
    @pytest.mark.asyncio
    async def test_get_model_client_raises_error_when_key_not_configured(self) -> None:
        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=None,
        )

        with pytest.raises(ValueError, match="GEMINI_API_KEY not configured"):
            async for _ in get_model_client(config):
                pass

    @pytest.mark.asyncio
    async def test_get_model_client_creates_client_with_api_key(self) -> None:
        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test-key"),
            gemini_model="gemini-pro",
        )

        async for client in get_model_client(config):
            assert client is not None
            assert client.model_name == "gemini-pro"
            break

    @pytest.mark.asyncio
    async def test_get_model_client_closes_client_on_exit(self) -> None:
        config = Settings(
            gitlab_token=SecretStr("test"),
            gemini_api_key=SecretStr("test-key"),
        )

        with patch("ai_code_reviewer.api.dependencies.GoogleGenAIClient") as mock_client_class:
            mock_instance = MagicMock()
            mock_instance.close = AsyncMock()
            mock_client_class.return_value = mock_instance

            async for _client in get_model_client(config):
                pass

            mock_instance.close.assert_called_once()


class TestGetContextFetcher:
    @pytest.mark.asyncio
    async def test_get_context_fetcher_returns_caching_wrapper(self) -> None:
        from ai_code_reviewer.context.caching import CachingContextFetcher
        from ai_code_reviewer.storage.cache import NullFileCache

        gitlab_client = MagicMock()
        file_cache = NullFileCache()

        fetcher = await get_context_fetcher(gitlab_client, file_cache)

        assert isinstance(fetcher, CachingContextFetcher)


class TestGetPromptStore:
    def test_get_prompt_store_creates_store(self, tmp_path) -> None:
        store = get_prompt_store(str(tmp_path))

        assert store is not None

    def test_get_prompt_store_caches_by_path(self, tmp_path) -> None:
        store1 = get_prompt_store(str(tmp_path))
        store2 = get_prompt_store(str(tmp_path))

        assert store1 is store2

    def test_get_prompt_store_different_paths_create_different_stores(self, tmp_path) -> None:
        path1 = tmp_path / "prompts1"
        path2 = tmp_path / "prompts2"
        path1.mkdir()
        path2.mkdir()

        store1 = get_prompt_store(str(path1))
        store2 = get_prompt_store(str(path2))

        assert store1 is not store2
