"""Tests for file summarizer."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_code_reviewer.context.summarizer import FileSummarizer, create_file_summarizer
from ai_code_reviewer.schemas.context import ContextConfig, FileContext


@pytest.fixture
def mock_model_client() -> AsyncMock:
    """Create a mock model client."""
    client = AsyncMock()
    client.model_name = "test-model"
    return client


@pytest.fixture
def mock_prompt_assembler() -> MagicMock:
    """Create a mock prompt assembler."""
    assembler = MagicMock()
    assembler.assemble_summarize_prompt.return_value = MagicMock()
    return assembler


class TestFileSummarizer:
    """Tests for FileSummarizer."""

    def test_should_summarize_large_file(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test that large files are marked for summarization."""
        config = ContextConfig(summarize_threshold_tokens=10000)
        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler, config)

        large_file = FileContext(
            path="large.py",
            content="x" * 100000,
            language="python",
            is_summarized=False,
            token_count=50000,
        )

        assert summarizer.should_summarize(large_file) is True

    def test_should_not_summarize_small_file(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test that small files are not marked for summarization."""
        config = ContextConfig(summarize_threshold_tokens=10000)
        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler, config)

        small_file = FileContext(
            path="small.py",
            content="print('hello')",
            language="python",
            is_summarized=False,
            token_count=100,
        )

        assert summarizer.should_summarize(small_file) is False

    def test_should_not_summarize_already_summarized(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test that already summarized files are not re-summarized."""
        config = ContextConfig(summarize_threshold_tokens=10000)
        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler, config)

        summarized_file = FileContext(
            path="file.py",
            content="summary",
            language="python",
            is_summarized=True,
            token_count=50000,
        )

        assert summarizer.should_summarize(summarized_file) is False

    def test_should_not_summarize_when_disabled(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test that summarization can be disabled via config."""
        config = ContextConfig(summarize_large_files=False, summarize_threshold_tokens=10000)
        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler, config)

        large_file = FileContext(
            path="large.py",
            content="x" * 100000,
            language="python",
            is_summarized=False,
            token_count=50000,
        )

        assert summarizer.should_summarize(large_file) is False

    @pytest.mark.asyncio
    async def test_summarize_file_success(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test successful file summarization."""
        from ai_code_reviewer.llm.base import TextGenerationResult, TokenUsage

        mock_model_client.generate_text.return_value = TextGenerationResult(
            content="# Summary\nThis file does X and Y.",
            raw_text="# Summary\nThis file does X and Y.",
            usage=TokenUsage(input_tokens=1000, output_tokens=50, total_tokens=1050),
            model="test-model",
            finish_reason="stop",
            latency_ms=100,
        )

        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler)

        original_file = FileContext(
            path="large.py",
            content="x" * 100000,
            language="python",
            is_summarized=False,
            token_count=50000,
        )

        result = await summarizer.summarize_file(original_file)

        assert result.path == original_file.path
        assert result.language == original_file.language
        assert result.is_summarized is True
        assert result.content == "# Summary\nThis file does X and Y."
        assert result.token_count < original_file.token_count
        mock_prompt_assembler.assemble_summarize_prompt.assert_called_once_with(original_file)

    @pytest.mark.asyncio
    async def test_summarize_file_handles_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test that summarization errors return original file."""
        mock_model_client.generate_text.side_effect = Exception("API error")

        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler)

        original_file = FileContext(
            path="file.py",
            content="original content",
            language="python",
            is_summarized=False,
            token_count=50000,
        )

        result = await summarizer.summarize_file(original_file)

        assert result == original_file
        assert result.is_summarized is False

    @pytest.mark.asyncio
    async def test_summarize_file_reraises_rate_limit_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test that rate limit errors are propagated for retry handling."""
        from ai_code_reviewer.llm.base import RateLimitError

        mock_model_client.generate_text.side_effect = RateLimitError(
            "Rate limited",
            retry_after_seconds=60,
        )

        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler)

        file_context = FileContext(
            path="file.py",
            content="code",
            language="python",
            is_summarized=False,
            token_count=100000,
        )

        with pytest.raises(RateLimitError):
            await summarizer.summarize_file(file_context)

    @pytest.mark.asyncio
    async def test_summarize_file_handles_model_error(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test that model errors return original file."""
        from ai_code_reviewer.llm.base import ModelError

        mock_model_client.generate_text.side_effect = ModelError(
            "Model unavailable",
            is_retryable=False,
        )

        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler)

        original_file = FileContext(
            path="file.py",
            content="original content",
            language="python",
            is_summarized=False,
            token_count=50000,
        )

        result = await summarizer.summarize_file(original_file)

        assert result == original_file
        assert result.is_summarized is False

    @pytest.mark.asyncio
    async def test_summarize_files_batch(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test batch summarization of files."""
        from ai_code_reviewer.llm.base import TextGenerationResult, TokenUsage

        mock_model_client.generate_text.return_value = TextGenerationResult(
            content="Summary content",
            raw_text="Summary content",
            usage=TokenUsage(input_tokens=1000, output_tokens=50, total_tokens=1050),
            model="test-model",
            finish_reason="stop",
            latency_ms=100,
        )

        config = ContextConfig(summarize_threshold_tokens=10000)
        summarizer = FileSummarizer(mock_model_client, mock_prompt_assembler, config)

        files = [
            FileContext(
                path="large.py",
                content="x" * 100000,
                language="python",
                is_summarized=False,
                token_count=50000,
            ),
            FileContext(
                path="small.py",
                content="print('hi')",
                language="python",
                is_summarized=False,
                token_count=100,
            ),
        ]

        result_files, count = await summarizer.summarize_files(files)

        assert len(result_files) == 2
        assert count == 1
        assert result_files[0].is_summarized is True
        assert result_files[1].is_summarized is False


class TestCreateFileSummarizer:
    """Tests for create_file_summarizer factory."""

    def test_create_file_summarizer(
        self,
        mock_model_client: AsyncMock,
        mock_prompt_assembler: MagicMock,
    ) -> None:
        """Test factory function creates summarizer correctly."""
        config = ContextConfig(summarize_threshold_tokens=20000)

        summarizer = create_file_summarizer(
            model_client=mock_model_client,
            prompt_assembler=mock_prompt_assembler,
            config=config,
        )

        assert isinstance(summarizer, FileSummarizer)
        assert summarizer._config.summarize_threshold_tokens == 20000
