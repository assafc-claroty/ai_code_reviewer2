"""Unit tests for Google API helper classes."""

import json
from unittest.mock import Mock

import pytest
from pydantic import BaseModel, Field

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    ModelError,
    RateLimitError,
    SchemaValidationError,
    TokenUsage,
)
from ai_code_reviewer.llm.google_helpers import (
    GoogleErrorHandler,
    GoogleRequestBuilder,
    GoogleResponseParser,
    pydantic_to_google_schema,
)
from ai_code_reviewer.schemas.prompts import AssembledPrompt, PromptParameters


class SampleOutput(BaseModel):
    """Sample model for testing schema conversion."""

    message: str
    count: int


class NestedOutput(BaseModel):
    """Nested model for testing schema conversion."""

    items: list[SampleOutput]
    total: int


class ModelWithConstraints(BaseModel):
    """Model with validation constraints for testing schema simplification."""

    name: str = Field(min_length=1, max_length=100)
    items: list[str] = Field(min_length=2)
    score: int = Field(ge=0, le=100)


class ModelWithOptionalFields(BaseModel):
    """Model with optional fields that generate anyOf in JSON schema."""

    required_field: str
    optional_string: str | None = None
    optional_int: int | None = None


class ModelWithDescriptionProperty(BaseModel):
    """Model with a property named 'description' - tests that property names aren't filtered."""

    title: str
    description: str
    category: str


class TestPydanticToGoogleSchema:
    """Tests for pydantic_to_google_schema function."""

    def test_simple_model_conversion(self) -> None:
        """Test converting a simple Pydantic model to Google schema."""
        schema = pydantic_to_google_schema(SampleOutput)

        assert "type" in schema
        assert schema["type"] == "object"
        assert "properties" in schema
        assert "message" in schema["properties"]
        assert "count" in schema["properties"]

    def test_removes_unsupported_keys(self) -> None:
        """Test that unsupported keys like title, description are removed."""
        schema = pydantic_to_google_schema(SampleOutput)

        assert "title" not in schema
        assert "description" not in schema
        assert "$defs" not in schema
        assert "definitions" not in schema

    def test_nested_model_conversion(self) -> None:
        """Test converting a nested Pydantic model."""
        schema = pydantic_to_google_schema(NestedOutput)

        assert "properties" in schema
        assert "items" in schema["properties"]
        assert "total" in schema["properties"]

    def test_removes_validation_constraints(self) -> None:
        """Test that validation constraints unsupported by Gemini are removed."""
        schema = pydantic_to_google_schema(ModelWithConstraints)

        name_schema = schema["properties"]["name"]
        assert "minLength" not in name_schema
        assert "maxLength" not in name_schema

        items_schema = schema["properties"]["items"]
        assert "minItems" not in items_schema

        score_schema = schema["properties"]["score"]
        assert "minimum" not in score_schema
        assert "maximum" not in score_schema

    def test_handles_optional_fields_anyof(self) -> None:
        """Test that anyOf unions (str | None) are resolved with nullable: true."""
        schema = pydantic_to_google_schema(ModelWithOptionalFields)

        assert "properties" in schema
        optional_str = schema["properties"]["optional_string"]
        optional_int = schema["properties"]["optional_int"]

        # anyOf should be resolved, not present
        assert "anyOf" not in optional_str
        assert "anyOf" not in optional_int

        # Should have the non-null type with nullable: true
        assert optional_str.get("type") == "string"
        assert optional_str.get("nullable") is True
        assert optional_int.get("type") == "integer"
        assert optional_int.get("nullable") is True

    def test_preserves_property_named_description(self) -> None:
        """Test that 'description' as a property NAME is preserved."""
        schema = pydantic_to_google_schema(ModelWithDescriptionProperty)

        assert "properties" in schema
        # 'description' property should exist
        assert "description" in schema["properties"]
        # It should have type info
        assert schema["properties"]["description"].get("type") == "string"
        # All properties should be in required
        assert "description" in schema.get("required", [])

    def test_removes_description_metadata_but_keeps_property(self) -> None:
        """Test that description metadata is removed but property names preserved."""
        schema = pydantic_to_google_schema(ModelWithDescriptionProperty)

        # The 'description' metadata key on individual properties should be removed
        for prop_name, prop_schema in schema["properties"].items():
            assert (
                "description" not in prop_schema
            ), f"Property '{prop_name}' should not have 'description' metadata"

        # But the 'description' property itself must exist
        assert "description" in schema["properties"]


class TestGoogleRequestBuilder:
    """Tests for GoogleRequestBuilder class."""

    @pytest.fixture
    def builder(self) -> GoogleRequestBuilder:
        """Create a request builder instance."""
        return GoogleRequestBuilder()

    @pytest.fixture
    def sample_prompt(self) -> AssembledPrompt:
        """Create a sample prompt for testing."""
        return AssembledPrompt(
            system_prompt="You are a helpful assistant.",
            user_prompt="What is 2 + 2?",
            parameters=PromptParameters(),
            prompt_versions={"base": "1.0"},
        )

    def test_build_contents(
        self, builder: GoogleRequestBuilder, sample_prompt: AssembledPrompt
    ) -> None:
        """Test building contents from prompt."""
        contents = builder.build_contents(sample_prompt)

        assert len(contents) == 1
        assert contents[0]["role"] == "user"
        assert "parts" in contents[0]
        assert len(contents[0]["parts"]) == 1
        assert "You are a helpful assistant." in contents[0]["parts"][0]["text"]
        assert "What is 2 + 2?" in contents[0]["parts"][0]["text"]

    def test_build_base_generation_kwargs(self, builder: GoogleRequestBuilder) -> None:
        """Test building base generation kwargs."""
        kwargs = builder.build_base_generation_kwargs(
            temperature=0.7,
            max_output_tokens=1024,
            top_p=0.9,
            top_k=40,
        )

        assert kwargs["temperature"] == 0.7
        assert kwargs["max_output_tokens"] == 1024
        assert kwargs["top_p"] == 0.9
        assert kwargs["top_k"] == 40
        assert "response_mime_type" not in kwargs

    def test_build_base_generation_kwargs_with_mime_type(
        self, builder: GoogleRequestBuilder
    ) -> None:
        """Test building kwargs with response mime type."""
        kwargs = builder.build_base_generation_kwargs(
            temperature=0.5,
            max_output_tokens=2048,
            top_p=0.95,
            top_k=None,
            response_mime_type="application/json",
        )

        assert kwargs["response_mime_type"] == "application/json"
        assert kwargs["top_k"] is None


class TestGoogleResponseParser:
    """Tests for GoogleResponseParser class."""

    @pytest.fixture
    def parser(self) -> GoogleResponseParser:
        """Create a response parser instance."""
        return GoogleResponseParser()

    def test_extract_usage_success(self, parser: GoogleResponseParser) -> None:
        """Test extracting usage from valid response."""
        mock_response = Mock()
        mock_response.usage_metadata.prompt_token_count = 100
        mock_response.usage_metadata.candidates_token_count = 50
        mock_response.usage_metadata.total_token_count = 150

        usage = parser.extract_usage(mock_response)

        assert isinstance(usage, TokenUsage)
        assert usage.input_tokens == 100
        assert usage.output_tokens == 50
        assert usage.total_tokens == 150

    def test_extract_usage_missing_metadata(self, parser: GoogleResponseParser) -> None:
        """Test extracting usage when metadata is missing."""
        mock_response = Mock()
        mock_response.usage_metadata = None

        usage = parser.extract_usage(mock_response)

        assert usage.input_tokens == 0
        assert usage.output_tokens == 0
        assert usage.total_tokens == 0

    def test_get_finish_reason_success(self, parser: GoogleResponseParser) -> None:
        """Test getting finish reason from valid response."""
        mock_response = Mock()
        mock_candidate = Mock()
        mock_candidate.finish_reason.name = "STOP"
        mock_response.candidates = [mock_candidate]

        reason = parser.get_finish_reason(mock_response)

        assert reason == "STOP"

    def test_get_finish_reason_no_candidates(self, parser: GoogleResponseParser) -> None:
        """Test getting finish reason when no candidates."""
        mock_response = Mock()
        mock_response.candidates = []

        reason = parser.get_finish_reason(mock_response)

        assert reason == "unknown"

    def test_get_finish_reason_error(self, parser: GoogleResponseParser) -> None:
        """Test getting finish reason when error occurs."""
        mock_response = Mock()
        mock_response.candidates = None

        reason = parser.get_finish_reason(mock_response)

        assert reason == "unknown"

    def test_parse_structured_output_success(self, parser: GoogleResponseParser) -> None:
        """Test parsing valid JSON output."""
        raw_text = json.dumps({"message": "Hello", "count": 42})

        result = parser.parse_structured_output(raw_text, SampleOutput, "test-model")

        assert isinstance(result, SampleOutput)
        assert result.message == "Hello"
        assert result.count == 42

    def test_parse_structured_output_invalid_json(self, parser: GoogleResponseParser) -> None:
        """Test parsing invalid JSON raises SchemaValidationError."""
        raw_text = "not valid json"

        with pytest.raises(SchemaValidationError) as exc_info:
            parser.parse_structured_output(raw_text, SampleOutput, "test-model")

        assert "Invalid JSON" in str(exc_info.value)
        assert exc_info.value.raw_output == raw_text

    def test_parse_structured_output_schema_mismatch(self, parser: GoogleResponseParser) -> None:
        """Test parsing JSON that doesn't match schema."""
        raw_text = json.dumps({"wrong_field": "value"})

        with pytest.raises(SchemaValidationError) as exc_info:
            parser.parse_structured_output(raw_text, SampleOutput, "test-model")

        assert "doesn't match schema" in str(exc_info.value)


class TestGoogleErrorHandler:
    """Tests for GoogleErrorHandler class."""

    @pytest.fixture
    def handler(self) -> GoogleErrorHandler:
        """Create an error handler instance."""
        return GoogleErrorHandler("test-model")

    def test_handle_rate_limit_error(self, handler: GoogleErrorHandler) -> None:
        """Test handling rate limit errors."""
        error = Exception("Rate limit exceeded for this request")

        with pytest.raises(RateLimitError) as exc_info:
            handler.handle_error(error)

        assert "Rate limit exceeded" in str(exc_info.value)
        assert exc_info.value.model == "test-model"
        assert exc_info.value.is_retryable is True

    def test_handle_quota_error(self, handler: GoogleErrorHandler) -> None:
        """Test handling quota errors."""
        error = Exception("Quota exceeded")

        with pytest.raises(RateLimitError):
            handler.handle_error(error)

    def test_handle_429_error(self, handler: GoogleErrorHandler) -> None:
        """Test handling 429 status code errors."""
        error = Exception("HTTP 429: Too Many Requests")

        with pytest.raises(RateLimitError):
            handler.handle_error(error)

    def test_handle_context_length_error(self, handler: GoogleErrorHandler) -> None:
        """Test handling context length errors."""
        error = Exception("Context length exceeded maximum")

        with pytest.raises(ContextLengthError) as exc_info:
            handler.handle_error(error)

        assert "Context too long" in str(exc_info.value)
        assert exc_info.value.model == "test-model"
        assert exc_info.value.is_retryable is False

    def test_handle_too_long_error(self, handler: GoogleErrorHandler) -> None:
        """Test handling 'too long' errors."""
        error = Exception("Input is too long")

        with pytest.raises(ContextLengthError):
            handler.handle_error(error)

    def test_handle_token_error(self, handler: GoogleErrorHandler) -> None:
        """Test handling token-related errors."""
        error = Exception("Token limit exceeded")

        with pytest.raises(ContextLengthError):
            handler.handle_error(error)

    def test_handle_generic_error(self, handler: GoogleErrorHandler) -> None:
        """Test handling generic errors."""
        error = Exception("Something went wrong")

        with pytest.raises(ModelError) as exc_info:
            handler.handle_error(error)

        assert "Generation failed" in str(exc_info.value)
        assert exc_info.value.model == "test-model"
        assert exc_info.value.is_retryable is False

    def test_handle_timeout_error_is_retryable(self, handler: GoogleErrorHandler) -> None:
        """Test that timeout errors are marked as retryable."""
        error = Exception("Connection timeout")

        with pytest.raises(ModelError) as exc_info:
            handler.handle_error(error)

        assert exc_info.value.is_retryable is True

    def test_handle_unavailable_error_is_retryable(self, handler: GoogleErrorHandler) -> None:
        """Test that unavailable errors are marked as retryable."""
        error = Exception("Service unavailable")

        with pytest.raises(ModelError) as exc_info:
            handler.handle_error(error)

        assert exc_info.value.is_retryable is True

    def test_preserves_original_error(self, handler: GoogleErrorHandler) -> None:
        """Test that original error is preserved."""
        original = ValueError("Original error message")

        with pytest.raises(ModelError) as exc_info:
            handler.handle_error(original)

        assert exc_info.value.original_error is original
