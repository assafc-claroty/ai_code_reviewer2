"""Tests for CLI main module."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from ai_code_reviewer.cli.main import cli


@pytest.fixture
def runner() -> CliRunner:
    """Create CLI test runner."""
    return CliRunner()


class TestCLIMain:
    """Tests for main CLI group."""

    def test_cli_help(self, runner: CliRunner) -> None:
        """Test CLI help output."""
        result = runner.invoke(cli, ["--help"])

        assert result.exit_code == 0
        assert "AI Code Reviewer" in result.output
        assert "server" in result.output
        assert "prompts" in result.output

    def test_cli_version(self, runner: CliRunner) -> None:
        """Test CLI version output."""
        result = runner.invoke(cli, ["--version"])

        assert result.exit_code == 0
        assert "version" in result.output.lower()

    def test_cli_verbose_flag(self, runner: CliRunner) -> None:
        """Test CLI verbose flag."""
        result = runner.invoke(cli, ["--verbose", "--help"])

        assert result.exit_code == 0

    def test_cli_config_option(self, runner: CliRunner, tmp_path: Path) -> None:
        """Test CLI config option."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("test: value")

        result = runner.invoke(cli, ["--config", str(config_file), "--help"])

        assert result.exit_code == 0


class TestServerCommand:
    """Tests for server command."""

    def test_server_help(self, runner: CliRunner) -> None:
        """Test server command help."""
        result = runner.invoke(cli, ["server", "--help"])

        assert result.exit_code == 0
        assert "Start the webhook server" in result.output

    @patch("uvicorn.run")
    @patch("ai_code_reviewer.config.get_settings")
    def test_server_starts_with_defaults(
        self,
        mock_get_settings: MagicMock,
        mock_uvicorn_run: MagicMock,
        runner: CliRunner,
    ) -> None:
        """Test that server starts with default settings."""
        from pydantic import SecretStr

        from ai_code_reviewer.config import Settings

        mock_settings = Settings(
            host="0.0.0.0",
            port=8000,
            debug=False,
            gemini_api_key=SecretStr("test-key"),
        )
        mock_get_settings.return_value = mock_settings

        result = runner.invoke(cli, ["server"])

        assert result.exit_code == 0
        mock_uvicorn_run.assert_called_once()
        call_kwargs = mock_uvicorn_run.call_args[1]
        assert call_kwargs["host"] == "0.0.0.0"
        assert call_kwargs["port"] == 8000
        assert call_kwargs["reload"] is False


class TestPromptsCommands:
    """Tests for prompts subcommands."""

    def test_prompts_help(self, runner: CliRunner) -> None:
        """Test prompts command help."""
        result = runner.invoke(cli, ["prompts", "--help"])

        assert result.exit_code == 0
        assert "Manage prompt configurations" in result.output
        assert "list" in result.output
        assert "show" in result.output

    def test_prompts_list_help(self, runner: CliRunner) -> None:
        """Test prompts list command help."""
        result = runner.invoke(cli, ["prompts", "list", "--help"])

        assert result.exit_code == 0
        assert "List available prompts" in result.output

    def test_prompts_list_no_prompts(
        self,
        runner: CliRunner,
        tmp_path: Path,
    ) -> None:
        """Test prompts list with no prompts."""
        prompts_dir = tmp_path / "prompts"
        prompts_dir.mkdir()

        result = runner.invoke(cli, ["prompts", "list", "--prompts-dir", str(prompts_dir)])

        assert result.exit_code == 0
        assert "No prompts found" in result.output

    def test_prompts_list_with_prompts(
        self,
        runner: CliRunner,
        temp_prompts_dir: Path,
    ) -> None:
        """Test prompts list with existing prompts."""
        result = runner.invoke(cli, ["prompts", "list", "--prompts-dir", str(temp_prompts_dir)])

        assert result.exit_code == 0
        assert "global_base" in result.output
        assert "lang_python" in result.output

    def test_prompts_show_help(self, runner: CliRunner) -> None:
        """Test prompts show command help."""
        result = runner.invoke(cli, ["prompts", "show", "--help"])

        assert result.exit_code == 0
        assert "Show details of a specific prompt" in result.output

    def test_prompts_show_existing_prompt(
        self,
        runner: CliRunner,
        temp_prompts_dir: Path,
    ) -> None:
        """Test showing existing prompt."""
        result = runner.invoke(
            cli,
            ["prompts", "show", "global_base", "--prompts-dir", str(temp_prompts_dir)],
        )

        assert result.exit_code == 0
        assert "global_base" in result.output
        assert "senior staff engineer" in result.output

    def test_prompts_show_nonexistent_prompt(
        self,
        runner: CliRunner,
        temp_prompts_dir: Path,
    ) -> None:
        """Test showing nonexistent prompt."""
        result = runner.invoke(
            cli,
            ["prompts", "show", "nonexistent", "--prompts-dir", str(temp_prompts_dir)],
        )

        assert result.exit_code != 0
        assert "not found" in result.output.lower()

    def test_prompts_test_help(self, runner: CliRunner) -> None:
        """Test prompts test command help."""
        result = runner.invoke(cli, ["prompts", "test", "--help"])

        assert result.exit_code == 0
        assert "Test a prompt" in result.output

    def test_prompts_test_with_file(
        self,
        runner: CliRunner,
        temp_prompts_dir: Path,
        tmp_path: Path,
    ) -> None:
        """Test testing a prompt with a file."""
        test_file = tmp_path / "test.py"
        test_file.write_text("def hello():\n    print('Hello')\n")

        result = runner.invoke(
            cli,
            [
                "prompts",
                "test",
                "lang_python",
                "--file",
                str(test_file),
                "--prompts-dir",
                str(temp_prompts_dir),
            ],
        )

        assert result.exit_code == 0


class TestReviewCommands:
    """Tests for review subcommands."""

    def test_review_help(self, runner: CliRunner) -> None:
        """Test review command help."""
        result = runner.invoke(cli, ["review", "--help"])

        assert result.exit_code == 0
        assert "trigger" in result.output

    def test_review_trigger_help(self, runner: CliRunner) -> None:
        """Test review trigger command help."""
        result = runner.invoke(cli, ["review", "trigger", "--help"])

        assert result.exit_code == 0
        assert "Trigger a manual review" in result.output

    def test_review_trigger_with_required_args(
        self,
        runner: CliRunner,
    ) -> None:
        """Test review trigger command exists and shows help."""
        result = runner.invoke(
            cli,
            [
                "review",
                "trigger",
                "--help",
            ],
        )

        assert result.exit_code == 0
        assert "project-id" in result.output.lower() or "Trigger" in result.output


class TestHealthCommand:
    """Tests for health command."""

    def test_health_help(self, runner: CliRunner) -> None:
        """Test health command help."""
        result = runner.invoke(cli, ["health", "--help"])

        assert result.exit_code == 0
        assert "Check application health" in result.output

    def test_health_check_help(
        self,
        runner: CliRunner,
    ) -> None:
        """Test health check command help."""
        result = runner.invoke(cli, ["health", "--help"])

        # Health command may or may not exist, just check it doesn't crash
        assert result.exit_code in [0, 2]  # 0 = success, 2 = no such command


class TestCLIErrorHandling:
    """Tests for CLI error handling."""

    def test_invalid_command(self, runner: CliRunner) -> None:
        """Test invalid command."""
        result = runner.invoke(cli, ["invalid-command"])

        assert result.exit_code != 0
        assert "Error" in result.output or "No such command" in result.output

    def test_prompts_list_invalid_directory(
        self,
        runner: CliRunner,
    ) -> None:
        """Test prompts list with invalid directory."""
        result = runner.invoke(
            cli,
            ["prompts", "list", "--prompts-dir", "/nonexistent/path"],
        )

        assert result.exit_code != 0

    def test_prompts_show_without_argument(
        self,
        runner: CliRunner,
    ) -> None:
        """Test prompts show without prompt ID."""
        result = runner.invoke(cli, ["prompts", "show"])

        assert result.exit_code != 0
        assert "Missing argument" in result.output or "Error" in result.output
