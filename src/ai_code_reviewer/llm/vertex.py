"""Google Vertex AI model client implementation."""

from typing import Any

import structlog

from ai_code_reviewer.llm.base import GenerationConfig
from ai_code_reviewer.llm.google_base import BaseGoogleModelClient

logger = structlog.get_logger(__name__)


class VertexAIClient(BaseGoogleModelClient):
    """Google Vertex AI client for production deployments.

    Uses the Vertex AI SDK for enterprise features like:
    - IAM-based authentication
    - VPC Service Controls
    - Customer-managed encryption keys
    - SLA guarantees
    """

    def __init__(
        self,
        project: str,
        location: str = "us-central1",
        model_name: str = "gemini-1.5-flash",
        *,
        default_config: GenerationConfig | None = None,
    ) -> None:
        """Initialize Vertex AI client.

        Args:
            project: GCP project ID
            location: GCP region for Vertex AI
            model_name: Gemini model to use
            default_config: Default generation configuration
        """
        super().__init__(model_name=model_name, default_config=default_config)

        try:
            import vertexai
            from vertexai.generative_models import GenerativeModel

            vertexai.init(project=project, location=location)
            self._model = GenerativeModel(model_name)
        except ImportError as e:
            raise ImportError(
                "Vertex AI SDK not installed. Install with: pip install google-cloud-aiplatform"
            ) from e

        self._project = project
        self._location = location
        self._logger = logger.bind(
            model=model_name,
            provider="vertex_ai",
            project=project,
            location=location,
        )

    def _get_model(self) -> Any:
        """Get the underlying Vertex AI model instance."""
        return self._model

    def _create_generation_config(
        self,
        config: GenerationConfig,
        response_mime_type: str | None = None,
        _response_schema: dict[str, Any] | None = None,
    ) -> Any:
        """Create Vertex AI-specific generation config."""
        from vertexai.generative_models import GenerationConfig as VertexGenConfig

        kwargs = self._build_base_generation_kwargs(config, response_mime_type)
        # Note: Vertex AI may not support response_schema in the same way as Google AI Studio
        # If needed, this can be extended

        return VertexGenConfig(**kwargs)


def create_vertex_client(
    project: str,
    location: str = "us-central1",
    model_name: str = "gemini-1.5-flash",
) -> VertexAIClient:
    """Create a Vertex AI client.

    Args:
        project: GCP project ID
        location: GCP region
        model_name: Model to use

    Returns:
        Configured Vertex AI client
    """
    return VertexAIClient(
        project=project,
        location=location,
        model_name=model_name,
    )
