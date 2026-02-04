"""Tests for LLM factory module."""

import pytest
from pydantic import SecretStr

from ai_code_reviewer.config import Settings
from ai_code_reviewer.llm.factory import (
    ModelClientRegistry,
    create_model_client,
    get_provider_from_settings,
)


class TestModelClientRegistry:
    """Tests for ModelClientRegistry."""

    def test_register_provider(self) -> None:
        """Test registering a new provider."""
        call_count = 0

        @ModelClientRegistry.register("test_provider")
        def create_test_client(_settings: Settings, model_type: str):
            nonlocal call_count
            call_count += 1
            return f"test_client_{model_type}"

        assert ModelClientRegistry.is_registered("test_provider")
        assert "test_provider" in ModelClientRegistry.get_available_providers()

    def test_create_registered_provider(self, test_settings: Settings) -> None:
        """Test creating a client from registered provider."""

        @ModelClientRegistry.register("test_provider_2")
        def create_test_client(_settings: Settings, model_type: str):
            return f"client_{model_type}"

        result = ModelClientRegistry.create("test_provider_2", test_settings, "fast")
        assert result == "client_fast"

    def test_create_unknown_provider_raises_error(self, test_settings: Settings) -> None:
        """Test that creating unknown provider raises ValueError."""
        with pytest.raises(ValueError, match="Unknown provider: nonexistent"):
            ModelClientRegistry.create("nonexistent", test_settings)

    def test_get_available_providers(self) -> None:
        """Test getting list of available providers."""
        providers = ModelClientRegistry.get_available_providers()

        assert isinstance(providers, list)
        assert "google_ai_studio" in providers
        assert "vertex_ai" in providers

    def test_is_registered_returns_true_for_existing(self) -> None:
        """Test is_registered returns True for existing provider."""
        assert ModelClientRegistry.is_registered("google_ai_studio")
        assert ModelClientRegistry.is_registered("vertex_ai")

    def test_is_registered_returns_false_for_nonexistent(self) -> None:
        """Test is_registered returns False for nonexistent provider."""
        assert not ModelClientRegistry.is_registered("nonexistent_provider")

    def test_register_overwrites_existing_provider(self) -> None:
        """Test that registering same provider twice overwrites."""

        @ModelClientRegistry.register("overwrite_test")
        def create_first(_settings: Settings, _model_type: str):
            return "first"

        @ModelClientRegistry.register("overwrite_test")
        def create_second(_settings: Settings, _model_type: str):
            return "second"

        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-key"),
        )
        result = ModelClientRegistry.create("overwrite_test", settings)
        assert result == "second"


class TestGeminiClientCreation:
    """Tests for Google AI Studio (Gemini) client creation."""

    def test_create_gemini_client_fast_model(self) -> None:
        """Test creating Gemini client with fast model."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-api-key"),
            gemini_model="gemini-2.5-flash",
            gemini_model_thorough="gemini-2.5-pro",
        )

        client = ModelClientRegistry.create("google_ai_studio", settings, "fast")

        assert client is not None
        assert client.model_name == "gemini-2.5-flash"

    def test_create_gemini_client_thorough_model(self) -> None:
        """Test creating Gemini client with thorough model."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-api-key"),
            gemini_model="gemini-2.5-flash",
            gemini_model_thorough="gemini-2.5-pro",
        )

        client = ModelClientRegistry.create("google_ai_studio", settings, "thorough")

        assert client is not None
        assert client.model_name == "gemini-2.5-pro"

    def test_create_gemini_client_missing_api_key_raises_error(self) -> None:
        """Test that missing GEMINI_API_KEY raises ValueError."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=None,
        )

        with pytest.raises(ValueError, match="GEMINI_API_KEY required"):
            ModelClientRegistry.create("google_ai_studio", settings)


class TestVertexClientCreation:
    """Tests for Vertex AI client creation."""

    def test_create_vertex_client_fast_model(self) -> None:
        """Test creating Vertex AI client with fast model."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            vertex_project="test-project",
            vertex_location="us-central1",
            gemini_model="gemini-2.5-flash",
            gemini_model_thorough="gemini-2.5-pro",
        )

        client = ModelClientRegistry.create("vertex_ai", settings, "fast")

        assert client is not None
        assert client.model_name == "gemini-2.5-flash"

    def test_create_vertex_client_thorough_model(self) -> None:
        """Test creating Vertex AI client with thorough model."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            vertex_project="test-project",
            vertex_location="us-central1",
            gemini_model="gemini-2.5-flash",
            gemini_model_thorough="gemini-2.5-pro",
        )

        client = ModelClientRegistry.create("vertex_ai", settings, "thorough")

        assert client is not None
        assert client.model_name == "gemini-2.5-pro"

    def test_create_vertex_client_missing_project_raises_error(self) -> None:
        """Test that missing VERTEX_PROJECT raises ValueError."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            vertex_project=None,
            use_vertex_ai=True,
        )

        with pytest.raises(ValueError, match="VERTEX_PROJECT required"):
            ModelClientRegistry.create("vertex_ai", settings)


class TestGetProviderFromSettings:
    """Tests for get_provider_from_settings function."""

    def test_returns_vertex_when_enabled(self) -> None:
        """Test that Vertex AI is returned when enabled."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            use_vertex_ai=True,
            vertex_project="test-project",
        )

        provider = get_provider_from_settings(settings)
        assert provider == "vertex_ai"

    def test_returns_google_ai_studio_by_default(self) -> None:
        """Test that Google AI Studio is returned by default."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            use_vertex_ai=False,
            gemini_api_key=SecretStr("test-key"),
        )

        provider = get_provider_from_settings(settings)
        assert provider == "google_ai_studio"

    def test_returns_google_ai_studio_when_vertex_not_set(self) -> None:
        """Test that Google AI Studio is returned when Vertex AI not configured."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-key"),
        )

        provider = get_provider_from_settings(settings)
        assert provider == "google_ai_studio"


class TestCreateModelClient:
    """Tests for create_model_client convenience function."""

    def test_create_model_client_default_provider(self) -> None:
        """Test creating model client with default provider."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-api-key"),
            gemini_model="gemini-2.5-flash",
        )

        client = create_model_client(settings, "fast")

        assert client is not None
        assert client.model_name == "gemini-2.5-flash"

    def test_create_model_client_vertex_provider(self) -> None:
        """Test creating model client with Vertex AI provider."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            use_vertex_ai=True,
            vertex_project="test-project",
            vertex_location="us-central1",
            gemini_model="gemini-2.5-flash",
        )

        client = create_model_client(settings, "fast")

        assert client is not None
        assert client.model_name == "gemini-2.5-flash"

    def test_create_model_client_thorough_type(self) -> None:
        """Test creating model client with thorough type."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-api-key"),
            gemini_model="gemini-2.5-flash",
            gemini_model_thorough="gemini-2.5-pro",
        )

        client = create_model_client(settings, "thorough")

        assert client is not None
        assert client.model_name == "gemini-2.5-pro"

    def test_create_model_client_defaults_to_fast(self) -> None:
        """Test that model client defaults to fast type."""
        settings = Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-api-key"),
            gemini_model="gemini-2.5-flash",
            gemini_model_thorough="gemini-2.5-pro",
        )

        client = create_model_client(settings)

        assert client is not None
        assert client.model_name == "gemini-2.5-flash"
