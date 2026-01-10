"""CLI entry point for AI Code Reviewer."""

from datetime import UTC
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from ai_code_reviewer import __version__

console = Console()


@click.group()
@click.version_option(version=__version__)
@click.option(
    "--config",
    type=click.Path(path_type=Path),
    help="Path to configuration file",
)
@click.option("-v", "--verbose", is_flag=True, help="Enable verbose output")
@click.pass_context
def cli(ctx: click.Context, config: Path | None, verbose: bool) -> None:
    """AI Code Reviewer - AI-powered code review using Google Gemini."""
    ctx.ensure_object(dict)
    ctx.obj["verbose"] = verbose
    ctx.obj["config"] = config


@cli.command()
def server() -> None:
    """Start the webhook server."""
    import uvicorn

    from ai_code_reviewer.config import get_settings

    settings = get_settings()
    console.print(f"[green]Starting server on {settings.host}:{settings.port}[/green]")

    uvicorn.run(
        "ai_code_reviewer.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )


@cli.group()
def prompts() -> None:
    """Manage prompt configurations."""
    pass


@prompts.command("list")
@click.option(
    "--prompts-dir",
    type=click.Path(exists=True, path_type=Path),
    default="prompts",
    help="Prompts directory",
)
def prompts_list(prompts_dir: Path) -> None:
    """List available prompts."""
    from ai_code_reviewer.prompts.store import PromptStore

    store = PromptStore(prompts_dir)
    store.load_all()

    versions = store.list_prompts()

    if not versions:
        console.print("[yellow]No prompts found[/yellow]")
        return

    table = Table(title="Available Prompts")
    table.add_column("ID", style="cyan")
    table.add_column("Version", style="green")
    table.add_column("Type", style="magenta")
    table.add_column("Language", style="yellow")

    for v in versions:
        table.add_row(v.id, v.version, v.type, v.language or "-")

    console.print(table)


@prompts.command("show")
@click.argument("prompt_id")
@click.option(
    "--prompts-dir",
    type=click.Path(exists=True, path_type=Path),
    default="prompts",
    help="Prompts directory",
)
def prompts_show(prompt_id: str, prompts_dir: Path) -> None:
    """Show details of a specific prompt."""
    from ai_code_reviewer.prompts.store import PromptNotFoundError, PromptStore

    store = PromptStore(prompts_dir)
    store.load_all()

    try:
        config = store.get_prompt(prompt_id)
    except PromptNotFoundError as e:
        console.print(f"[red]Prompt '{prompt_id}' not found[/red]")
        raise SystemExit(1) from e

    console.print(f"[bold cyan]Prompt: {config.id}[/bold cyan]")
    console.print(f"Version: {config.version}")
    console.print(f"Type: {config.type}")
    if config.language:
        console.print(f"Language: {config.language}")
    if config.extends:
        console.print(f"Extends: {config.extends}")

    if config.system_prompt:
        console.print("\n[bold]System Prompt:[/bold]")
        console.print(config.system_prompt[:500] + "..." if len(config.system_prompt) > 500 else config.system_prompt)


@prompts.command("test")
@click.argument("prompt_id")
@click.option(
    "--prompts-dir",
    type=click.Path(exists=True, path_type=Path),
    default="prompts",
    help="Prompts directory",
)
@click.option("--file", type=click.Path(exists=True, path_type=Path), help="File to test review")
def prompts_test(prompt_id: str, prompts_dir: Path, file: Path | None) -> None:
    """Test a prompt with a sample file."""
    from datetime import datetime

    from ai_code_reviewer.context import detect_language
    from ai_code_reviewer.prompts.assembler import PromptAssembler
    from ai_code_reviewer.prompts.store import PromptNotFoundError, PromptStore
    from ai_code_reviewer.schemas.context import (
        ContextArtifact,
        DiffContext,
        FileContext,
        MRMetadataContext,
        RelatedContext,
        RepoContext,
    )

    store = PromptStore(prompts_dir)
    store.load_all()

    try:
        store.get_prompt(prompt_id)
    except PromptNotFoundError as e:
        console.print(f"[red]Prompt '{prompt_id}' not found[/red]")
        raise SystemExit(1) from e

    if file:
        content = file.read_text()
        language = detect_language(str(file))
    else:
        content = "def hello():\n    print('Hello, World!')\n"
        language = "python"

    # Create mock context
    file_context = FileContext(
        path=str(file) if file else "test.py",
        content=content,
        language=language,
        is_summarized=False,
        token_count=len(content) // 4,
    )

    context_artifact = ContextArtifact(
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
            total_additions=len(content.split("\n")),
            total_deletions=0,
            total_files=1,
        ),
        repo_context=RepoContext(readme=None, contributing=None, style_guides=[], architecture_docs=[]),
        related_context=RelatedContext(imports=[], tests=[], interfaces=[], models=[]),
        total_tokens=1000,
        summarization_applied=False,
    )

    assembler = PromptAssembler(store)
    prompt = assembler.assemble_file_review_prompt(
        file_context=file_context,
        context_artifact=context_artifact,
    )

    console.print("[bold]Assembled Prompt:[/bold]")
    console.print("\n[cyan]--- System Prompt ---[/cyan]")
    console.print(prompt.system_prompt[:1000] + "..." if len(prompt.system_prompt) > 1000 else prompt.system_prompt)
    console.print("\n[cyan]--- User Prompt ---[/cyan]")
    console.print(prompt.user_prompt[:1000] + "..." if len(prompt.user_prompt) > 1000 else prompt.user_prompt)
    console.print("\n[green]Prompt assembly successful![/green]")


@cli.group()
def review() -> None:
    """Manual review operations."""
    pass


@review.command("trigger")
@click.option("--platform", default="gitlab", help="Platform (gitlab, github)")
@click.option("--project-id", required=True, type=int, help="Project ID")
@click.option("--mr-iid", required=True, type=int, help="MR internal ID")
@click.option("--force", is_flag=True, help="Force re-review")
def review_trigger(platform: str, project_id: int, mr_iid: int, force: bool) -> None:
    """Trigger a manual review."""
    import asyncio

    from ai_code_reviewer.review.orchestrator import schedule_review
    from ai_code_reviewer.schemas.mr import ReviewRequest

    console.print(f"[cyan]Triggering review for {platform} project {project_id} MR {mr_iid}[/cyan]")

    request = ReviewRequest(
        platform=platform,
        project_id=project_id,
        mr_iid=mr_iid,
        project_path="manual",
        action="manual",
        sha="unknown",
        source_branch="unknown",
        target_branch="unknown",
        title="Manual Review",
        author_username="cli",
        force=force,
    )

    try:
        asyncio.run(schedule_review(request))
        console.print("[green]Review completed![/green]")
    except Exception as e:
        console.print(f"[red]Review failed: {e}[/red]")
        raise SystemExit(1) from e


@cli.command()
def health() -> None:
    """Check application health."""
    from ai_code_reviewer.config import get_settings

    console.print("[bold]Health Check[/bold]")

    try:
        settings = get_settings()
        console.print("[green]✓[/green] Configuration loaded")

        if settings.gitlab_token:
            console.print("[green]✓[/green] GitLab token configured")
        else:
            console.print("[yellow]![/yellow] GitLab token not configured")

        if settings.gemini_api_key:
            console.print("[green]✓[/green] Gemini API key configured")
        else:
            console.print("[red]✗[/red] Gemini API key not configured")

        console.print(f"\n[bold]Environment:[/bold] {settings.app_env}")
        console.print(f"[bold]Prompts Directory:[/bold] {settings.prompts_dir}")

    except Exception as e:
        console.print(f"[red]✗[/red] Health check failed: {e}")
        raise SystemExit(1) from e


if __name__ == "__main__":
    cli()
