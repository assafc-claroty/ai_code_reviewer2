"""Factory for creating model clients using registry pattern.

This module implements the Open/Closed Principle by using a registry pattern.
New LLM providers can be added by registering them without modifying existing code.
"""

from collections.abc import Callable
from typing import ClassVar, Literal

import structlog

from ai_code_reviewer.config import Settings
from ai_code_reviewer.llm.base import ModelClient

logger = structlog.get_logger(__name__)

# Type alias for client factory functions
type ClientFactory = Callable[[Settings, str], ModelClient]


class ModelClientRegistry:
    """Registry for model client factories.

    Implements the Open/Closed Principle: open for extension (new providers
    can be registered) but closed for modification (existing code doesn't
    need to change when adding new providers).

    Example:
        # Register a new provider
        @ModelClientRegistry.register("openai")
        def create_openai_client(settings: Settings, model_type: str) -> OpenAIClient:
            return OpenAIClient(api_key=settings.openai_api_key)

        # Create a client
        client = ModelClientRegistry.create("openai", settings, "fast")
    """

    _factories: ClassVar[dict[str, ClientFactory]] = {}

    @classmethod
    def register(cls, provider: str) -> Callable[[ClientFactory], ClientFactory]:
        """Decorator to register a client factory.

        Args:
            provider: Unique identifier for the provider

        Returns:
            Decorator that registers the factory function

        Example:
            @ModelClientRegistry.register("my_provider")
            def create_my_client(settings: Settings, model_type: str) -> MyClient:
                return MyClient(...)
        """

        def decorator(factory: ClientFactory) -> ClientFactory:
            if provider in cls._factories:
                logger.warning(
                    "Overwriting existing provider registration",
                    provider=provider,
                )
            cls._factories[provider] = factory
            logger.debug("Registered model client factory", provider=provider)
            return factory

        return decorator

    @classmethod
    def create(
        cls,
        provider: str,
        settings: Settings,
        model_type: str = "fast",
    ) -> ModelClient:
        """Create a model client from the registry.

        Args:
            provider: Provider identifier (e.g., "google_ai_studio", "vertex_ai")
            settings: Application settings
            model_type: Type of model ("fast" or "thorough")

        Returns:
            Configured model client

        Raises:
            ValueError: If provider is not registered
        """
        if provider not in cls._factories:
            available = list(cls._factories.keys())
            raise ValueError(f"Unknown provider: {provider}. Available providers: {available}")

        log = logger.bind(provider=provider, model_type=model_type)
        log.info("Creating model client from registry")

        return cls._factories[provider](settings, model_type)

    @classmethod
    def get_available_providers(cls) -> list[str]:
        """Get list of registered provider names.

        Returns:
            List of available provider identifiers
        """
        return list(cls._factories.keys())

    @classmethod
    def is_registered(cls, provider: str) -> bool:
        """Check if a provider is registered.

        Args:
            provider: Provider identifier to check

        Returns:
            True if provider is registered
        """
        return provider in cls._factories


# Register Google AI Studio (Gemini) provider
@ModelClientRegistry.register("google_ai_studio")
def _create_gemini_client(settings: Settings, model_type: str) -> ModelClient:
    """Create Google AI Studio Gemini client."""
    from ai_code_reviewer.llm.client import GoogleGenAIClient

    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY required for Google AI Studio")

    model_name = (
        settings.gemini_model_thorough if model_type == "thorough" else settings.gemini_model
    )

    return GoogleGenAIClient(
        model_name=model_name,
        api_key=settings.gemini_api_key.get_secret_value(),
    )


# Register Vertex AI provider
@ModelClientRegistry.register("vertex_ai")
def _create_vertex_client(settings: Settings, model_type: str) -> ModelClient:
    """Create Google Vertex AI client."""
    from ai_code_reviewer.llm.client import GoogleGenAIClient

    if not settings.vertex_project:
        raise ValueError("VERTEX_PROJECT required for Vertex AI")

    model_name = (
        settings.gemini_model_thorough if model_type == "thorough" else settings.gemini_model
    )

    return GoogleGenAIClient(
        model_name=model_name,
        vertexai=True,
        project=settings.vertex_project,
        location=settings.vertex_location,
    )


def get_provider_from_settings(settings: Settings) -> str:
    """Determine the provider based on settings.

    Args:
        settings: Application settings

    Returns:
        Provider identifier string
    """
    if settings.use_vertex_ai:
        return "vertex_ai"
    return "google_ai_studio"


def create_model_client(
    settings: Settings,
    model_type: Literal["fast", "thorough"] = "fast",
) -> ModelClient:
    """Create a model client based on configuration.

    This is a convenience function that determines the provider from settings
    and delegates to the registry.

    Args:
        settings: Application settings
        model_type: Type of model to use:
            - "fast": Quick reviews (gemini-2.5-flash)
            - "thorough": Detailed reviews (gemini-2.5-pro)

    Returns:
        Configured model client

    Raises:
        ValueError: If required configuration is missing
    """
    provider = get_provider_from_settings(settings)
    return ModelClientRegistry.create(provider, settings, model_type)
