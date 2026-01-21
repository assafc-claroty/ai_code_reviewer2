"""Google Gemini (Google AI Studio) model client implementation."""

from typing import Any

import google.generativeai as genai
import structlog
from google.generativeai.types import GenerationConfig as GeminiGenConfig

from ai_code_reviewer.llm.base import GenerationConfig
from ai_code_reviewer.llm.google_base import BaseGoogleModelClient

logger = structlog.get_logger(__name__)


class GeminiClient(BaseGoogleModelClient):
    """Google AI Studio Gemini client.

    Uses the Google Generative AI SDK for direct API access.
    Suitable for development and prototyping.
    """

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        *,
        default_config: GenerationConfig | None = None,
    ) -> None:
        """Initialize Gemini client.

        Args:
            api_key: Google AI Studio API key
            model_name: Gemini model to use
            default_config: Default generation configuration
        """
        super().__init__(model_name=model_name, default_config=default_config)
        genai.configure(api_key=api_key)
        self._model = genai.GenerativeModel(model_name)
        self._logger = logger.bind(model=model_name, provider="google_ai_studio")

    def _get_model(self) -> Any:
        """Get the underlying Gemini model instance."""
        return self._model

    def _create_generation_config(
        self,
        config: GenerationConfig,
        response_mime_type: str | None = None,
        response_schema: dict[str, Any] | None = None,
    ) -> GeminiGenConfig:
        """Create Gemini-specific generation config."""
        kwargs = self._build_base_generation_kwargs(config, response_mime_type)

        if response_schema:
            kwargs["response_schema"] = response_schema

        return GeminiGenConfig(**kwargs)
