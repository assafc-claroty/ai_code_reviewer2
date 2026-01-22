"""Context building schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ContextConfig(BaseModel):
    """Configuration for context building."""

    model_config = ConfigDict(strict=True)

    max_tokens: int = Field(default=150000, ge=1000, description="Maximum tokens for context")
    max_related_files: int = Field(default=20, ge=0, description="Maximum related files to include")
    include_readme: bool = Field(default=True, description="Include README in context")
    include_contributing: bool = Field(default=True, description="Include CONTRIBUTING guide")
    include_style_guides: bool = Field(default=True, description="Include style guide files")
    summarize_large_files: bool = Field(default=True, description="Summarize files over threshold")
    large_file_threshold_lines: int = Field(
        default=500, ge=100, description="Lines threshold for summarization"
    )
    summarize_threshold_tokens: int = Field(
        default=50000, ge=1000, description="Token threshold for LLM-based summarization"
    )
    include_tests: bool = Field(default=True, description="Include test files for changed code")
    include_imports: bool = Field(
        default=True, description="Include direct imports of changed files"
    )
    skip_unknown_language: bool = Field(
        default=True, description="Skip files with unknown/unrecognized language"
    )
    max_file_tokens: int = Field(
        default=500_000,
        ge=1000,
        description="Max tokens per file for review (safety threshold below model context limit)",
    )


class FileContext(BaseModel):
    """Context for a single file."""

    model_config = ConfigDict(strict=True)

    path: str = Field(description="File path")
    content: str = Field(description="File content or summary")
    language: str = Field(description="Detected language")
    is_summarized: bool = Field(default=False, description="Was content summarized")
    token_count: int = Field(ge=0, description="Token count for this file")


class DiffContext(BaseModel):
    """Context from the MR diff."""

    model_config = ConfigDict(strict=True)

    changed_files: list[FileContext] = Field(
        default_factory=list, description="Changed files with diffs"
    )
    total_additions: int = Field(ge=0, description="Total lines added")
    total_deletions: int = Field(ge=0, description="Total lines deleted")
    total_files: int = Field(ge=0, description="Total files changed")


class RepoContext(BaseModel):
    """Repository-level context."""

    model_config = ConfigDict(strict=True)

    readme: str | None = Field(default=None, description="README content")
    contributing: str | None = Field(default=None, description="CONTRIBUTING content")
    style_guides: list[FileContext] = Field(default_factory=list, description="Style guide files")
    architecture_docs: list[FileContext] = Field(
        default_factory=list, description="Architecture documentation"
    )


class RelatedContext(BaseModel):
    """Context from related files."""

    model_config = ConfigDict(strict=True)

    imports: list[FileContext] = Field(default_factory=list, description="Imported files")
    tests: list[FileContext] = Field(default_factory=list, description="Related test files")
    interfaces: list[FileContext] = Field(
        default_factory=list, description="Interface/type definitions"
    )
    models: list[FileContext] = Field(default_factory=list, description="Database models")


class MRMetadataContext(BaseModel):
    """MR metadata for context."""

    model_config = ConfigDict(strict=True)

    title: str = Field(description="MR title")
    description: str | None = Field(default=None, description="MR description")
    author: str = Field(description="Author username")
    source_branch: str = Field(description="Source branch")
    target_branch: str = Field(description="Target branch")
    labels: list[str] = Field(default_factory=list, description="MR labels")


class ContextArtifact(BaseModel):
    """Complete context artifact for a review."""

    model_config = ConfigDict(strict=True)

    artifact_id: str = Field(description="Unique artifact ID")
    run_id: str = Field(description="Associated run ID")
    created_at: datetime = Field(description="When artifact was created")
    mr_metadata: MRMetadataContext = Field(description="MR metadata")
    diff_context: DiffContext = Field(description="Diff context")
    repo_context: RepoContext = Field(description="Repository context")
    related_context: RelatedContext = Field(description="Related files context")
    total_tokens: int = Field(ge=0, description="Total token count")
    summarization_applied: bool = Field(default=False, description="Was summarization applied")
    storage_path: str | None = Field(default=None, description="Path to full artifact on disk")


class LanguageInfo(BaseModel):
    """Information about a detected language."""

    model_config = ConfigDict(strict=True)

    name: str = Field(description="Language name")
    extensions: list[str] = Field(description="File extensions")
    file_count: int = Field(ge=0, description="Number of files")
    line_count: int = Field(ge=0, description="Total lines in language")


class ContextSummary(BaseModel):
    """Summary of context for logging/metrics."""

    model_config = ConfigDict(strict=True)

    total_files: int = Field(ge=0, description="Total files in context")
    total_tokens: int = Field(ge=0, description="Total tokens")
    languages: list[LanguageInfo] = Field(default_factory=list, description="Languages detected")
    summarization_applied: bool = Field(default=False, description="Was summarization needed")
    truncation_applied: bool = Field(default=False, description="Was truncation needed")
