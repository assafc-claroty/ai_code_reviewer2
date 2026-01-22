"""Tests for file reviewer."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_code_reviewer.review.file_reviewer import FileReviewer
from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    ContextConfig,
    DiffContext,
    FileContext,
    MRMetadataContext,
    RelatedContext,
    RepoContext,
)


@pytest.fixture
def mock_model_client() -> AsyncMock:
    """Create a mock model client."""
    client = AsyncMock()
    client.model_name = "test-model"
    return client


@pytest.fixture
def mock_prompt_assembler() -> MagicMock:
    """Create a mock prompt assembler."""
    return MagicMock()


@pytest.fixture
def sample_context_artifact() -> ContextArtifact:
    """Create a sample context artifact for testing."""
    from datetime import UTC, datetime

    return ContextArtifact(
        artifact_id="ctx_test123",
        run_id="run_test123",
        created_at=datetime.now(UTC),
        mr_metadata=MRMetadataContext(
            title="Test MR",
            description="Test description",
            author="testuser",
            source_branch="feature",
            target_branch="main",
            labels=[],
        ),
        diff_context=DiffContext(
            changed_files=[],
            total_additions=10,
            total_deletions=5,
            total_files=1,
        ),
        repo_context=RepoContext(readme=None, contributing=None),
        related_context=RelatedContext(),
        total_tokens=1000,
        summarization_applied=False,
    )


class TestFileReviewer:
    """Tests for FileReviewer."""

    @pytest.mark.asyncio
    async def test_review_file_skips_large_files(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
    ) -> None:
        """Test that files exceeding token limit are skipped."""
        config = ContextConfig(max_file_tokens=100_000)
        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler, config)

        large_file = FileContext(
            path="large_file.py",
            content="x" * 10000,
            language="python",
            is_summarized=False,
            token_count=config.max_file_tokens + 1000,
        )

        result = await reviewer.review_file(large_file, sample_context_artifact)

        assert result.findings == []
        assert result.input_tokens == 0
        assert result.output_tokens == 0
        mock_model_client.generate.assert_not_called()

    @pytest.mark.asyncio
    async def test_review_file_processes_normal_files(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
    ) -> None:
        """Test that normal-sized files are processed."""
        from ai_code_reviewer.llm.base import GenerationResult, TokenUsage
        from ai_code_reviewer.schemas.review import FileReviewOutput

        mock_model_client.generate.return_value = GenerationResult(
            content=FileReviewOutput(findings=[]),
            raw_text="{}",
            usage=TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150),
            model="test-model",
            finish_reason="stop",
            latency_ms=100,
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)

        normal_file = FileContext(
            path="normal_file.py",
            content="print('hello')",
            language="python",
            is_summarized=False,
            token_count=100,
        )

        result = await reviewer.review_file(normal_file, sample_context_artifact)

        mock_model_client.generate.assert_called_once()
        assert result.input_tokens == 100
        assert result.output_tokens == 50

    @pytest.mark.asyncio
    async def test_review_file_respects_config_token_limit(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
    ) -> None:
        """Test that config-based token limit is respected."""
        config = ContextConfig(max_file_tokens=5000)
        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler, config)

        file_context = FileContext(
            path="file.py",
            content="code",
            language="python",
            is_summarized=False,
            token_count=10000,
        )

        result = await reviewer.review_file(file_context, sample_context_artifact)

        assert result.findings == []
        mock_model_client.generate.assert_not_called()


@pytest.fixture
def sample_file_context() -> FileContext:
    """Create a sample file context for testing."""
    return FileContext(
        path="test_file.py",
        content="def test(): pass",
        language="python",
        is_summarized=False,
        token_count=100,
    )


class TestFileReviewerErrorHandling:
    """Tests for FileReviewer error handling paths."""

    @pytest.mark.asyncio
    async def test_handles_schema_validation_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test that schema validation errors are handled gracefully."""
        from ai_code_reviewer.llm.base import SchemaValidationError

        mock_model_client.generate.side_effect = SchemaValidationError(
            "Invalid schema",
            raw_output='{"findings": []}',
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)
        result = await reviewer.review_file(sample_file_context, sample_context_artifact)

        assert result.findings == []
        assert result.input_tokens == 0

    @pytest.mark.asyncio
    async def test_handles_context_length_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test that context length errors are handled gracefully."""
        from ai_code_reviewer.llm.base import ContextLengthError

        mock_model_client.generate.side_effect = ContextLengthError(
            "Context too long",
            max_tokens=100000,
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)
        result = await reviewer.review_file(sample_file_context, sample_context_artifact)

        assert result.findings == []
        assert result.input_tokens == 0

    @pytest.mark.asyncio
    async def test_handles_output_truncated_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test that output truncated errors are handled gracefully."""
        from ai_code_reviewer.llm.base import OutputTruncatedError

        mock_model_client.generate.side_effect = OutputTruncatedError(
            "Output truncated",
            finish_reason="length",
            raw_output='{"findings": []}',
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)
        result = await reviewer.review_file(sample_file_context, sample_context_artifact)

        assert result.findings == []

    @pytest.mark.asyncio
    async def test_salvages_findings_from_truncated_output(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test salvaging valid findings from truncated LLM output."""
        from ai_code_reviewer.llm.base import OutputTruncatedError

        valid_partial_json = """{
            "findings": [{
                "file_path": "test.py",
                "line_start": 1,
                "line_end": 2,
                "severity": "medium",
                "category": "correctness",
                "message": "Test finding message",
                "suggestion": null,
                "code_snippet": null,
                "is_blocking": false
            }]
        }"""

        mock_model_client.generate.side_effect = OutputTruncatedError(
            "Output truncated",
            finish_reason="length",
            raw_output=valid_partial_json,
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)
        result = await reviewer.review_file(sample_file_context, sample_context_artifact)

        assert len(result.findings) == 1
        assert result.findings[0].message == "Test finding message"
        # File path should be mapped to the actual file being reviewed
        assert result.findings[0].file_path == sample_file_context.path

    @pytest.mark.asyncio
    async def test_salvages_findings_from_schema_validation_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test salvaging findings when schema validation fails."""
        from ai_code_reviewer.llm.base import SchemaValidationError

        raw_output = """{
            "findings": [{
                "file_path": "ignored.py",
                "line_start": 10,
                "line_end": 15,
                "severity": "high",
                "category": "security",
                "message": "Security issue found",
                "suggestion": "Fix it",
                "code_snippet": null,
                "is_blocking": true
            }]
        }"""

        mock_model_client.generate.side_effect = SchemaValidationError(
            "Extra field in output",
            raw_output=raw_output,
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)
        result = await reviewer.review_file(sample_file_context, sample_context_artifact)

        assert len(result.findings) == 1
        assert result.findings[0].severity.value == "high"
        assert result.findings[0].category.value == "security"

    @pytest.mark.asyncio
    async def test_reraises_rate_limit_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test that rate limit errors are re-raised for retry handling."""
        from ai_code_reviewer.llm.base import RateLimitError

        mock_model_client.generate.side_effect = RateLimitError(
            "Rate limited",
            retry_after_seconds=60,
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)

        with pytest.raises(RateLimitError):
            await reviewer.review_file(sample_file_context, sample_context_artifact)

    @pytest.mark.asyncio
    async def test_reraises_retryable_model_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test that retryable model errors are re-raised."""
        from ai_code_reviewer.llm.base import ModelError

        mock_model_client.generate.side_effect = ModelError(
            "Transient error",
            is_retryable=True,
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)

        with pytest.raises(ModelError):
            await reviewer.review_file(sample_file_context, sample_context_artifact)

    @pytest.mark.asyncio
    async def test_skips_non_retryable_model_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test that non-retryable model errors skip the file."""
        from ai_code_reviewer.llm.base import ModelError

        mock_model_client.generate.side_effect = ModelError(
            "Permanent error",
            is_retryable=False,
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)
        result = await reviewer.review_file(sample_file_context, sample_context_artifact)

        assert result.findings == []
        assert result.input_tokens == 0

    @pytest.mark.asyncio
    async def test_returns_empty_when_salvage_has_no_valid_json(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact: ContextArtifact,
        sample_file_context: FileContext,
    ) -> None:
        """Test handling when salvage attempt finds no valid JSON."""
        from ai_code_reviewer.llm.base import SchemaValidationError

        mock_model_client.generate.side_effect = SchemaValidationError(
            "Invalid output",
            raw_output="not valid json at all",
        )

        reviewer = FileReviewer(mock_model_client, mock_prompt_assembler)
        result = await reviewer.review_file(sample_file_context, sample_context_artifact)

        assert result.findings == []


class TestMaxFileTokensConfig:
    """Tests for max_file_tokens configuration."""

    def test_default_max_file_tokens_is_reasonable(self) -> None:
        """Test default max_file_tokens is set to a reasonable value."""
        config = ContextConfig()
        assert config.max_file_tokens == 500_000
        assert config.max_file_tokens < 1_000_000  # Less than Gemini's context limit

    def test_max_file_tokens_minimum_validation(self) -> None:
        """Test that max_file_tokens has minimum validation."""
        config = ContextConfig(max_file_tokens=10000)
        assert config.max_file_tokens == 10000

        with pytest.raises(ValueError):
            ContextConfig(max_file_tokens=500)
