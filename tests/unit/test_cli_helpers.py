"""Unit tests for CLI test helpers."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from ai_code_reviewer.cli.test_helpers import (
    create_file_context,
    create_mock_context_artifact,
    display_assembled_prompt,
)
from ai_code_reviewer.schemas.context import ContextArtifact, FileContext


class TestCreateFileContext:
    """Tests for create_file_context function."""

    def test_create_with_no_file(self) -> None:
        """Test creating file context without a real file."""
        context = create_file_context(None)

        assert isinstance(context, FileContext)
        assert context.path == "test.py"
        assert context.language == "python"
        assert "def hello():" in context.content
        assert context.is_summarized is False
        assert context.token_count > 0

    def test_create_with_python_file(self, tmp_path: Path) -> None:
        """Test creating file context from a Python file."""
        test_file = tmp_path / "example.py"
        test_file.write_text("def foo():\n    return 42\n")

        context = create_file_context(test_file)

        assert context.path == str(test_file)
        assert context.language == "python"
        assert "def foo():" in context.content
        assert "return 42" in context.content

    def test_create_with_javascript_file(self, tmp_path: Path) -> None:
        """Test creating file context from a JavaScript file."""
        test_file = tmp_path / "script.js"
        test_file.write_text("const x = 1;\nconsole.log(x);\n")

        context = create_file_context(test_file)

        assert context.path == str(test_file)
        assert context.language == "javascript"
        assert "const x = 1;" in context.content

    def test_token_count_estimation(self, tmp_path: Path) -> None:
        """Test that token count is estimated correctly."""
        content = "a" * 100  # 100 characters
        test_file = tmp_path / "test.py"
        test_file.write_text(content)

        context = create_file_context(test_file)

        # Token count is len(content) // 4
        assert context.token_count == 25


class TestCreateMockContextArtifact:
    """Tests for create_mock_context_artifact function."""

    def test_creates_artifact_with_file_context(self) -> None:
        """Test creating mock artifact with file context."""
        file_context = create_file_context(None)

        artifact = create_mock_context_artifact(file_context)

        assert isinstance(artifact, ContextArtifact)
        assert artifact.artifact_id == "test_artifact"
        assert artifact.run_id == "test_run"

    def test_mr_metadata_populated(self) -> None:
        """Test that MR metadata is properly populated."""
        file_context = create_file_context(None)

        artifact = create_mock_context_artifact(file_context)

        assert artifact.mr_metadata.title == "Test Review"
        assert artifact.mr_metadata.description == "Testing prompt"
        assert artifact.mr_metadata.author == "tester"
        assert artifact.mr_metadata.source_branch == "feature/test"
        assert artifact.mr_metadata.target_branch == "main"
        assert artifact.mr_metadata.labels == []

    def test_diff_context_includes_file(self) -> None:
        """Test that diff context includes the file."""
        file_context = create_file_context(None)

        artifact = create_mock_context_artifact(file_context)

        assert len(artifact.diff_context.changed_files) == 1
        assert artifact.diff_context.changed_files[0] == file_context
        assert artifact.diff_context.total_files == 1
        assert artifact.diff_context.total_deletions == 0
        assert artifact.diff_context.total_additions > 0

    def test_repo_context_empty(self) -> None:
        """Test that repo context is empty."""
        file_context = create_file_context(None)

        artifact = create_mock_context_artifact(file_context)

        assert artifact.repo_context.readme is None
        assert artifact.repo_context.contributing is None
        assert artifact.repo_context.style_guides == []
        assert artifact.repo_context.architecture_docs == []

    def test_related_context_empty(self) -> None:
        """Test that related context is empty."""
        file_context = create_file_context(None)

        artifact = create_mock_context_artifact(file_context)

        assert artifact.related_context.imports == []
        assert artifact.related_context.tests == []
        assert artifact.related_context.interfaces == []
        assert artifact.related_context.models == []

    def test_total_tokens_set(self) -> None:
        """Test that total tokens is set."""
        file_context = create_file_context(None)

        artifact = create_mock_context_artifact(file_context)

        assert artifact.total_tokens == 1000
        assert artifact.summarization_applied is False


class TestDisplayAssembledPrompt:
    """Tests for display_assembled_prompt function."""

    @pytest.fixture
    def mock_console(self) -> Mock:
        """Create a mock console."""
        return Mock()

    def test_displays_short_prompts(self, mock_console: Mock) -> None:
        """Test displaying prompts shorter than max length."""
        display_assembled_prompt(
            mock_console,
            system_prompt="Short system prompt",
            user_prompt="Short user prompt",
            max_length=1000,
        )

        # Verify print was called with expected content
        calls = mock_console.print.call_args_list
        assert len(calls) >= 4  # Header, system, header, user, success

        # Check system prompt was printed without truncation
        system_call_found = any("Short system prompt" in str(call) for call in calls)
        assert system_call_found

        # Check user prompt was printed without truncation
        user_call_found = any("Short user prompt" in str(call) for call in calls)
        assert user_call_found

    def test_truncates_long_system_prompt(self, mock_console: Mock) -> None:
        """Test truncation of long system prompts."""
        long_prompt = "A" * 2000

        display_assembled_prompt(
            mock_console,
            system_prompt=long_prompt,
            user_prompt="Short",
            max_length=100,
        )

        # Find the call with truncated system prompt
        calls = mock_console.print.call_args_list
        truncated_found = any("A" * 100 + "..." in str(call) for call in calls)
        assert truncated_found

    def test_truncates_long_user_prompt(self, mock_console: Mock) -> None:
        """Test truncation of long user prompts."""
        long_prompt = "B" * 2000

        display_assembled_prompt(
            mock_console,
            system_prompt="Short",
            user_prompt=long_prompt,
            max_length=100,
        )

        # Find the call with truncated user prompt
        calls = mock_console.print.call_args_list
        truncated_found = any("B" * 100 + "..." in str(call) for call in calls)
        assert truncated_found

    def test_displays_headers(self, mock_console: Mock) -> None:
        """Test that headers are displayed."""
        display_assembled_prompt(
            mock_console,
            system_prompt="System",
            user_prompt="User",
        )

        calls = [str(call) for call in mock_console.print.call_args_list]
        combined = " ".join(calls)

        assert "Assembled Prompt" in combined
        assert "System Prompt" in combined
        assert "User Prompt" in combined

    def test_displays_success_message(self, mock_console: Mock) -> None:
        """Test that success message is displayed."""
        display_assembled_prompt(
            mock_console,
            system_prompt="System",
            user_prompt="User",
        )

        calls = [str(call) for call in mock_console.print.call_args_list]
        combined = " ".join(calls)

        assert "successful" in combined

    def test_custom_max_length(self, mock_console: Mock) -> None:
        """Test custom max length parameter."""
        prompt = "X" * 100

        display_assembled_prompt(
            mock_console,
            system_prompt=prompt,
            user_prompt=prompt,
            max_length=50,
        )

        # Should truncate at 50 chars
        calls = mock_console.print.call_args_list
        truncated_found = any("X" * 50 + "..." in str(call) for call in calls)
        assert truncated_found
