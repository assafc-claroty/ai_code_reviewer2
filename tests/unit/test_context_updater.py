"""Tests for context updater."""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from ai_code_reviewer.context.updater import ContextUpdater, create_context_updater
from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    DiffContext,
    FileContext,
    MRMetadataContext,
    RelatedContext,
    RepoContext,
)


@pytest.fixture
def mock_token_estimator() -> Mock:
    """Create a mock token estimator."""
    estimator = Mock()
    estimator.estimate_repo_context_tokens.return_value = 100
    estimator.estimate_related_context_tokens.return_value = 50
    return estimator


@pytest.fixture
def sample_context_artifact() -> ContextArtifact:
    """Create a sample context artifact for testing."""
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
            changed_files=[
                FileContext(
                    path="file1.py",
                    content="original content",
                    language="python",
                    is_summarized=False,
                    token_count=1000,
                ),
                FileContext(
                    path="file2.py",
                    content="more content",
                    language="python",
                    is_summarized=False,
                    token_count=2000,
                ),
            ],
            total_additions=100,
            total_deletions=50,
            total_files=2,
        ),
        repo_context=RepoContext(readme="# Test", contributing=None),
        related_context=RelatedContext(),
        total_tokens=3000,
        summarization_applied=False,
    )


class TestContextUpdater:
    """Tests for ContextUpdater."""

    def test_with_summarized_files_creates_new_context(
        self,
        mock_token_estimator: Mock,
        sample_context_artifact: ContextArtifact,
    ) -> None:
        """Test that with_summarized_files creates a new context with updated files."""
        updater = ContextUpdater(token_estimator=mock_token_estimator)

        summarized_files = [
            FileContext(
                path="file1.py",
                content="summarized content",
                language="python",
                is_summarized=True,
                token_count=200,
            ),
            FileContext(
                path="file2.py",
                content="summarized more",
                language="python",
                is_summarized=True,
                token_count=300,
            ),
        ]

        result = updater.with_summarized_files(sample_context_artifact, summarized_files)

        assert result.artifact_id == sample_context_artifact.artifact_id
        assert result.run_id == sample_context_artifact.run_id
        assert result.summarization_applied is True
        assert result.diff_context.changed_files == summarized_files
        assert result.diff_context.total_additions == 100
        assert result.diff_context.total_deletions == 50

    def test_with_summarized_files_recalculates_tokens(
        self,
        mock_token_estimator: Mock,
        sample_context_artifact: ContextArtifact,
    ) -> None:
        """Test that token count is recalculated after summarization."""
        updater = ContextUpdater(token_estimator=mock_token_estimator)

        summarized_files = [
            FileContext(
                path="file1.py",
                content="summary",
                language="python",
                is_summarized=True,
                token_count=200,
            ),
        ]

        result = updater.with_summarized_files(sample_context_artifact, summarized_files)

        # 200 (file tokens) + 100 (repo) + 50 (related)
        assert result.total_tokens == 350
        mock_token_estimator.estimate_repo_context_tokens.assert_called_once()
        mock_token_estimator.estimate_related_context_tokens.assert_called_once()

    def test_with_summarized_files_preserves_metadata(
        self,
        mock_token_estimator: Mock,
        sample_context_artifact: ContextArtifact,
    ) -> None:
        """Test that MR metadata and other context are preserved."""
        updater = ContextUpdater(token_estimator=mock_token_estimator)

        summarized_files = [
            FileContext(
                path="file1.py",
                content="summary",
                language="python",
                is_summarized=True,
                token_count=100,
            ),
        ]

        result = updater.with_summarized_files(sample_context_artifact, summarized_files)

        assert result.mr_metadata == sample_context_artifact.mr_metadata
        assert result.repo_context == sample_context_artifact.repo_context
        assert result.related_context == sample_context_artifact.related_context
        assert result.created_at == sample_context_artifact.created_at
        assert result.storage_path == sample_context_artifact.storage_path

    def test_with_summarized_files_does_not_modify_original(
        self,
        mock_token_estimator: Mock,
        sample_context_artifact: ContextArtifact,
    ) -> None:
        """Test that the original context is not modified (immutability)."""
        updater = ContextUpdater(token_estimator=mock_token_estimator)
        original_token_count = sample_context_artifact.total_tokens
        original_summarization_flag = sample_context_artifact.summarization_applied

        summarized_files = [
            FileContext(
                path="file1.py",
                content="summary",
                language="python",
                is_summarized=True,
                token_count=100,
            ),
        ]

        _ = updater.with_summarized_files(sample_context_artifact, summarized_files)

        # Original should be unchanged
        assert sample_context_artifact.total_tokens == original_token_count
        assert sample_context_artifact.summarization_applied == original_summarization_flag
        assert len(sample_context_artifact.diff_context.changed_files) == 2


class TestCreateContextUpdater:
    """Tests for create_context_updater factory function."""

    def test_creates_updater_with_default_estimator(self) -> None:
        """Test that factory creates updater with default token estimator."""
        updater = create_context_updater()
        assert isinstance(updater, ContextUpdater)

    def test_creates_updater_with_custom_estimator(self, mock_token_estimator: Mock) -> None:
        """Test that factory accepts custom token estimator."""
        updater = create_context_updater(token_estimator=mock_token_estimator)
        assert isinstance(updater, ContextUpdater)
        assert updater._token_estimator is mock_token_estimator
