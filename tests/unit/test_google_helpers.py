"""Unit tests for Google API helper classes."""

import json
from unittest.mock import Mock

import pytest
from pydantic import BaseModel

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    ModelError,
    RateLimitError,
    SchemaValidationError,
    TokenUsage,
)
from ai_code_reviewer.llm.helpers import (
    GoogleErrorHandler,
    GoogleResponseParser,
)


class SampleOutput(BaseModel):
    """Sample model for testing schema conversion."""

    message: str
    count: int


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

    def test_get_finish_reason_string_enum(self, parser: GoogleResponseParser) -> None:
        """Test getting finish reason when finish_reason is a string (not enum)."""
        mock_response = Mock()
        mock_candidate = Mock()
        mock_candidate.finish_reason = "STOP"
        mock_response.candidates = [mock_candidate]

        reason = parser.get_finish_reason(mock_response)

        assert reason == "STOP"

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
