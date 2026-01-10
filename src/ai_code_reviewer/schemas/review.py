"""Review-related Pydantic schemas."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class Severity(str, Enum):
    """Finding severity levels."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Category(str, Enum):
    """Finding categories."""

    CORRECTNESS = "correctness"
    SECURITY = "security"
    PERFORMANCE = "performance"
    MAINTAINABILITY = "maintainability"
    RELIABILITY = "reliability"
    STYLE = "style"
    DOCUMENTATION = "documentation"
    TESTING = "testing"
    CI_CD = "ci_cd"
    ARCHITECTURE = "architecture"


class FileFinding(BaseModel):
    """A single finding within a file."""

    model_config = ConfigDict(strict=True, frozen=True)

    file_path: str = Field(min_length=1, description="Path to the file")
    line_start: int = Field(ge=1, description="Starting line number")
    line_end: int = Field(ge=1, description="Ending line number")
    severity: Severity = Field(description="Severity level of the finding")
    category: Category = Field(description="Category of the finding")
    message: str = Field(
        min_length=1, max_length=2000, description="Description of the issue"
    )
    suggestion: str | None = Field(
        default=None, max_length=2000, description="Suggested fix"
    )
    code_snippet: str | None = Field(
        default=None, max_length=500, description="Relevant code snippet"
    )
    is_blocking: bool = Field(
        default=False, description="Whether this blocks merge"
    )


class CrossFileIssue(BaseModel):
    """An issue spanning multiple files."""

    model_config = ConfigDict(strict=True, frozen=True)

    files: list[str] = Field(min_length=2, description="Affected files")
    severity: Severity = Field(description="Severity level")
    category: Category = Field(description="Category of the issue")
    message: str = Field(description="Brief issue description")
    description: str = Field(description="Detailed explanation")


class ReviewSummary(BaseModel):
    """High-level review summary."""

    model_config = ConfigDict(strict=True, frozen=True)

    executive_summary: str = Field(
        max_length=1000, description="2-3 sentence executive summary"
    )
    risk_level: Severity = Field(description="Overall risk level")
    can_merge: bool = Field(description="Whether MR can be merged")
    blocking_issues_count: int = Field(ge=0, description="Number of blocking issues")
    total_findings_count: int = Field(ge=0, description="Total number of findings")
    recommendations: list[str] = Field(
        default_factory=list, description="Recommended actions"
    )


class InlineComment(BaseModel):
    """Comment to post as inline review."""

    model_config = ConfigDict(strict=True)

    file_path: str = Field(description="Path to the file")
    line: int = Field(ge=1, description="Line number for the comment")
    body: str = Field(min_length=1, description="Comment body in markdown")
    finding_id: str = Field(description="ID of the associated finding")


class ReviewResult(BaseModel):
    """Complete review result for an MR/PR."""

    model_config = ConfigDict(strict=True)

    run_id: str = Field(description="Unique identifier for this review run")
    mr_iid: int = Field(description="Merge request internal ID")
    project_id: int = Field(description="Project/repository ID")
    created_at: datetime = Field(description="When the review was created")
    summary: ReviewSummary = Field(description="Review summary")
    file_findings: list[FileFinding] = Field(
        default_factory=list, description="Per-file findings"
    )
    cross_file_issues: list[CrossFileIssue] = Field(
        default_factory=list, description="Cross-file issues"
    )
    inline_comments: list[InlineComment] = Field(
        default_factory=list, description="Comments to post inline"
    )


class RunMetrics(BaseModel):
    """Metrics for a review run."""

    model_config = ConfigDict(strict=True)

    total_duration_ms: int = Field(ge=0, description="Total run duration in ms")
    context_build_ms: int = Field(ge=0, description="Context building time in ms")
    llm_call_ms: int = Field(ge=0, description="LLM API call time in ms")
    publish_ms: int = Field(ge=0, description="Comment publishing time in ms")
    input_tokens: int = Field(ge=0, description="Input tokens consumed")
    output_tokens: int = Field(ge=0, description="Output tokens generated")
    total_cost_usd: float = Field(ge=0.0, description="Estimated cost in USD")
    files_reviewed: int = Field(ge=0, description="Number of files reviewed")
    findings_count: int = Field(ge=0, description="Number of findings generated")


class ReviewRunStatus(str, Enum):
    """Status of a review run."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ReviewTrigger(str, Enum):
    """What triggered the review."""

    WEBHOOK = "webhook"
    MANUAL = "manual"
    SCHEDULED = "scheduled"


class ReviewRun(BaseModel):
    """A single review execution run."""

    model_config = ConfigDict(strict=True)

    run_id: str = Field(description="Unique identifier for this run")
    mr_iid: int = Field(description="Merge request internal ID")
    project_id: int = Field(description="Project/repository ID")
    mr_sha: str = Field(min_length=7, description="Commit SHA of the MR head")
    trigger: ReviewTrigger = Field(description="What triggered this review")
    status: ReviewRunStatus = Field(description="Current status of the run")
    created_at: datetime = Field(description="When the run was created")
    completed_at: datetime | None = Field(
        default=None, description="When the run completed"
    )
    prompt_versions: dict[str, str] = Field(
        default_factory=dict, description="Prompt ID to version mapping"
    )
    context_artifact_id: str | None = Field(
        default=None, description="ID of the context artifact"
    )
    result: ReviewResult | None = Field(default=None, description="Review result")
    error: str | None = Field(default=None, description="Error message if failed")
    metrics: RunMetrics | None = Field(default=None, description="Run metrics")


# Output schemas for LLM responses
class FileReviewOutput(BaseModel):
    """Structured output from per-file LLM review."""

    model_config = ConfigDict(strict=True)

    findings: list[FileFinding] = Field(
        default_factory=list, description="Findings for this file"
    )


class SynthesisOutput(BaseModel):
    """Structured output from project-wide synthesis."""

    model_config = ConfigDict(strict=True)

    summary: str = Field(description="Executive summary")
    risk_level: Severity = Field(description="Overall risk level")
    can_merge: bool = Field(description="Merge recommendation")
    cross_file_issues: list[CrossFileIssue] = Field(
        default_factory=list, description="Cross-file issues identified"
    )
    recommendations: list[str] = Field(
        default_factory=list, description="Recommended actions"
    )
