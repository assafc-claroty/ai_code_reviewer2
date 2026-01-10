"""CLI test helpers for prompt testing."""

from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from ai_code_reviewer.context import detect_language
from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    DiffContext,
    FileContext,
    MRMetadataContext,
    RelatedContext,
    RepoContext,
)

if TYPE_CHECKING:
    from rich.console import Console


def create_file_context(file_path: Path | None) -> FileContext:
    """Create file context for testing.

    Args:
        file_path: Optional path to a real file to use

    Returns:
        FileContext for testing
    """
    if file_path:
        content = file_path.read_text()
        language = detect_language(str(file_path))
        path = str(file_path)
    else:
        content = "def hello():\n    print('Hello, World!')\n"
        language = "python"
        path = "test.py"

    return FileContext(
        path=path,
        content=content,
        language=language,
        is_summarized=False,
        token_count=len(content) // 4,
    )


def create_mock_context_artifact(file_context: FileContext) -> ContextArtifact:
    """Create a mock context artifact for prompt testing.

    Args:
        file_context: The file context to include

    Returns:
        Mock ContextArtifact for testing
    """
    return ContextArtifact(
        artifact_id="test_artifact",
        run_id="test_run",
        created_at=datetime.now(UTC),
        mr_metadata=MRMetadataContext(
            title="Test Review",
            description="Testing prompt",
            author="tester",
            source_branch="feature/test",
            target_branch="main",
            labels=[],
        ),
        diff_context=DiffContext(
            changed_files=[file_context],
            total_additions=len(file_context.content.split("\n")),
            total_deletions=0,
            total_files=1,
        ),
        repo_context=RepoContext(
            readme=None,
            contributing=None,
            style_guides=[],
            architecture_docs=[],
        ),
        related_context=RelatedContext(
            imports=[],
            tests=[],
            interfaces=[],
            models=[],
        ),
        total_tokens=1000,
        summarization_applied=False,
    )


def display_assembled_prompt(
    console: "Console",
    system_prompt: str,
    user_prompt: str,
    max_length: int = 1000,
) -> None:
    """Display assembled prompt with truncation.

    Args:
        console: Rich console for output
        system_prompt: System prompt text
        user_prompt: User prompt text
        max_length: Maximum length before truncation
    """
    console.print("[bold]Assembled Prompt:[/bold]")
    console.print("\n[cyan]--- System Prompt ---[/cyan]")

    if len(system_prompt) > max_length:
        console.print(system_prompt[:max_length] + "...")
    else:
        console.print(system_prompt)

    console.print("\n[cyan]--- User Prompt ---[/cyan]")

    if len(user_prompt) > max_length:
        console.print(user_prompt[:max_length] + "...")
    else:
        console.print(user_prompt)

    console.print("\n[green]Prompt assembly successful![/green]")
