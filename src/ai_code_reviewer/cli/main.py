"""CLI entry point for AI Code Reviewer."""

from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import click
from rich.console import Console
from rich.table import Table

from ai_code_reviewer import __version__

if TYPE_CHECKING:
    from ai_code_reviewer.schemas.validation import ValidationResult

console = Console()


def handle_prompt_not_found(prompt_id: str, error: Exception) -> NoReturn:
    """Handle PromptNotFoundError consistently.

    Args:
        prompt_id: The prompt ID that was not found
        error: The exception that was raised

    Raises:
        SystemExit: Always raises with exit code 1
    """
    console.print(f"[red]Prompt '{prompt_id}' not found[/red]")
    raise SystemExit(1) from error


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

    from ai_code_reviewer.config import get_settings
    from ai_code_reviewer.review.factory import ReviewServiceFactory

    ctx.obj["settings"] = get_settings()
    ctx.obj["factory"] = ReviewServiceFactory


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

    if not prompt_id or not prompt_id.strip():
        console.print("[red]Error: prompt_id cannot be empty[/red]")
        raise SystemExit(1)

    store = PromptStore(prompts_dir)
    store.load_all()

    try:
        config = store.get_prompt(prompt_id.strip())
    except PromptNotFoundError as e:
        handle_prompt_not_found(prompt_id, e)

    console.print(f"[bold cyan]Prompt: {config.id}[/bold cyan]")
    console.print(f"Version: {config.version}")
    console.print(f"Type: {config.type}")
    if config.language:
        console.print(f"Language: {config.language}")
    if config.extends:
        console.print(f"Extends: {config.extends}")

    if config.system_prompt:
        console.print("\n[bold]System Prompt:[/bold]")
        console.print(
            config.system_prompt[:500] + "..."
            if len(config.system_prompt) > 500
            else config.system_prompt
        )


@prompts.command("test")
@click.argument("prompt_id")
@click.option(
    "--prompts-dir",
    type=click.Path(exists=True, path_type=Path),
    default="prompts",
    help="Prompts directory",
)
@click.option("--file", type=click.Path(exists=True, path_type=Path), help="File to test review")
def prompts_test(  # pylint: disable=too-many-locals
    prompt_id: str, prompts_dir: Path, file: Path | None
) -> None:
    """Test a prompt with a sample file."""
    from ai_code_reviewer.cli.test_helpers import (
        create_file_context,
        create_mock_context_artifact,
        display_assembled_prompt,
    )
    from ai_code_reviewer.prompts.assembler import PromptAssembler
    from ai_code_reviewer.prompts.store import PromptNotFoundError, PromptStore

    store = PromptStore(prompts_dir)
    store.load_all()

    try:
        store.get_prompt(prompt_id)
    except PromptNotFoundError as e:
        handle_prompt_not_found(prompt_id, e)

    file_context = create_file_context(file)
    context_artifact = create_mock_context_artifact(file_context)

    from ai_code_reviewer.prompts.hierarchy import PromptHierarchyResolver
    from ai_code_reviewer.prompts.parameters import PromptParameterMerger
    from ai_code_reviewer.prompts.renderer import PromptTemplateRenderer

    resolver = PromptHierarchyResolver(store)
    renderer = PromptTemplateRenderer()
    merger = PromptParameterMerger()

    assembler = PromptAssembler(store, resolver, renderer, merger)
    prompt = assembler.assemble_file_review_prompt(
        file_context=file_context, context_artifact=context_artifact
    )

    display_assembled_prompt(console, prompt.system_prompt, prompt.user_prompt)


@cli.group()
def review() -> None:
    """Manual review operations."""


@review.command("trigger")
@click.option("--platform", default="gitlab", help="Platform (gitlab, github)")
@click.option("--project-id", required=True, type=int, help="Project ID")
@click.option("--mr-iid", required=True, type=int, help="MR internal ID")
@click.option("--force", is_flag=True, help="Force re-review")
@click.pass_context
def review_trigger(
    ctx: click.Context,
    platform: str,
    project_id: int,
    mr_iid: int,
    force: bool,
) -> None:
    """Trigger a manual review."""
    import asyncio

    from ai_code_reviewer.schemas.mr import ReviewRequest

    factory = ctx.obj["factory"]
    settings = ctx.obj["settings"]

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

    async def run_review() -> None:
        await factory.create_and_run_gitlab_review(request, settings)

    try:
        asyncio.run(run_review())
        console.print("[green]Review completed![/green]")
    except Exception as e:
        console.print(f"[red]Review failed: {e}[/red]")
        raise SystemExit(1) from e


def _display_validation_result(result: "ValidationResult") -> None:
    from ai_code_reviewer.schemas.validation import ValidationStatus

    if result.status == ValidationStatus.SUCCESS:
        console.print(f"[green]✓[/green] {result.service}: {result.message}")
    elif result.status == ValidationStatus.FAILED:
        console.print(
            f"[red]✗[/red] {result.service}: {result.message}"
            + (f" ({result.error})" if result.error else "")
        )
    else:
        console.print(f"[yellow]⊘[/yellow] {result.service}: {result.message}")


@cli.command()
@click.option("--validate", is_flag=True, help="Run full API key/token validation")
@click.pass_context
def health(ctx: click.Context, validate: bool) -> None:
    """Check application health."""
    import asyncio

    console.print("[bold]Health Check[/bold]")

    try:
        settings = ctx.obj["settings"]
        console.print("[green]✓[/green] Configuration loaded")

        if not validate:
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
            return

        from ai_code_reviewer.schemas.validation import ValidationStatus
        from ai_code_reviewer.startup.validation import StartupValidator

        async def run_validation() -> None:
            validator = StartupValidator(settings)
            report = await validator.validate_all()
            for result in report.results:
                _display_validation_result(result)
            console.print(f"\n[bold]Overall:[/bold] {report.overall_status.value}")
            if report.overall_status == ValidationStatus.FAILED:
                raise SystemExit(1)

        asyncio.run(run_validation())
    except Exception as e:
        console.print(f"[red]✗[/red] Health check failed: {e}")
        raise SystemExit(1) from e


if __name__ == "__main__":
    cli()
