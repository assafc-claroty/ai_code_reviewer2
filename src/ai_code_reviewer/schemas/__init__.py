"""Pydantic schemas for data models."""

from ai_code_reviewer.schemas.context import ContextArtifact, ContextConfig
from ai_code_reviewer.schemas.mr import DiffPosition, MergeRequest, MRChanges
from ai_code_reviewer.schemas.prompts import AssembledPrompt, PromptConfig, PromptVersion
from ai_code_reviewer.schemas.review import (
    Category,
    CrossFileIssue,
    FileFinding,
    InlineComment,
    ReviewResult,
    ReviewRun,
    ReviewSummary,
    RunMetrics,
    Severity,
)
from ai_code_reviewer.schemas.validation import (
    ValidationReport,
    ValidationResult,
    ValidationStatus,
)
from ai_code_reviewer.schemas.validation_builder import ValidationResultBuilder

__all__ = [
    "AssembledPrompt",
    "Category",
    "ContextArtifact",
    # Context schemas
    "ContextConfig",
    "CrossFileIssue",
    "DiffPosition",
    "FileFinding",
    "InlineComment",
    "MRChanges",
    # MR schemas
    "MergeRequest",
    # Prompt schemas
    "PromptConfig",
    "PromptVersion",
    "ReviewResult",
    "ReviewRun",
    "ReviewSummary",
    "RunMetrics",
    # Review schemas
    "Severity",
    # Validation schemas
    "ValidationReport",
    "ValidationResult",
    "ValidationResultBuilder",
    "ValidationStatus",
]
