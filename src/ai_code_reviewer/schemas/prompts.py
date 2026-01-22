"""Prompt configuration and versioning schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PromptParameters(BaseModel):
    """Parameters for LLM generation."""

    model_config = ConfigDict(strict=True)

    temperature: float = Field(default=0.1, ge=0.0, le=2.0, description="Sampling temperature")
    max_output_tokens: int = Field(
        default=16384, ge=1, le=32768, description="Maximum output tokens"
    )
    top_p: float = Field(default=0.95, ge=0.0, le=1.0, description="Top-p sampling")
    top_k: int | None = Field(default=None, ge=1, description="Top-k sampling")


class PromptDefaults(BaseModel):
    """Default settings for prompts."""

    model_config = ConfigDict(strict=True)

    tone: str = Field(default="professional", description="Review tone")
    strictness: str = Field(
        default="balanced",
        pattern=r"^(strict|balanced|lenient)$",
        description="Review strictness level",
    )
    focus_areas: list[str] = Field(
        default_factory=lambda: [
            "correctness",
            "security",
            "performance",
            "maintainability",
        ],
        description="Areas to focus on",
    )


class PatternCheck(BaseModel):
    """A pattern-based check definition."""

    model_config = ConfigDict(strict=True)

    id: str = Field(description="Check identifier")
    pattern: str = Field(description="Regex pattern to match")
    severity: str = Field(description="Severity if pattern matches")
    message: str = Field(description="Message to include in finding")


class PathOverride(BaseModel):
    """Path-specific prompt overrides."""

    model_config = ConfigDict(strict=True)

    path_prefix: str = Field(description="Path prefix to match")
    extra_rules: str = Field(description="Additional rules for this path")
    disabled_checks: list[str] = Field(
        default_factory=list, description="Checks to disable for this path"
    )


class PromptConfig(BaseModel):
    """Configuration for a prompt template."""

    model_config = ConfigDict(strict=True)

    version: str = Field(pattern=r"^\d+\.\d+$", description="Prompt version (semver major.minor)")
    id: str = Field(min_length=1, description="Unique prompt identifier")
    type: str = Field(
        pattern=r"^(base|project|language|synthesis|path_override|summarize)$",
        description="Prompt type",
    )
    extends: str | None = Field(default=None, description="Parent prompt ID to extend")
    language: str | None = Field(default=None, description="Language this prompt applies to")
    file_patterns: list[str] = Field(
        default_factory=list, description="File patterns this prompt applies to"
    )
    system_prompt: str | None = Field(default=None, description="System prompt content")
    context_injection: str | None = Field(
        default=None, description="Context to inject into prompts"
    )
    parameters: PromptParameters = Field(
        default_factory=PromptParameters, description="Generation parameters"
    )
    defaults: PromptDefaults = Field(default_factory=PromptDefaults, description="Default settings")
    checks: list[PatternCheck] = Field(default_factory=list, description="Pattern-based checks")
    path_overrides: dict[str, PathOverride] = Field(
        default_factory=dict, description="Path-specific overrides"
    )
    output_schema: dict[str, Any] | None = Field(
        default=None, description="JSON schema for structured output"
    )
    user_prompt_template: str | None = Field(
        default=None, description="Jinja2 template for user prompt (overrides default)"
    )


class PromptVersion(BaseModel):
    """A versioned prompt record."""

    model_config = ConfigDict(strict=True)

    id: str = Field(description="Prompt identifier")
    version: str = Field(description="Version string")
    type: str = Field(description="Prompt type")
    language: str | None = Field(default=None, description="Associated language")
    content_hash: str = Field(description="SHA256 hash of content")
    created_at: datetime = Field(description="When this version was created")
    is_active: bool = Field(default=True, description="Is this the active version")


class AssembledPrompt(BaseModel):
    """A fully assembled prompt ready for LLM."""

    model_config = ConfigDict(strict=True)

    system_prompt: str = Field(description="Complete system prompt")
    user_prompt: str = Field(description="User prompt with context")
    parameters: PromptParameters = Field(description="Generation parameters")
    prompt_versions: dict[str, str] = Field(description="Map of prompt ID to version used")
    output_schema: dict[str, Any] | None = Field(
        default=None, description="JSON schema for structured output"
    )


class PromptTemplate(BaseModel):
    """A Jinja2 template for prompts."""

    model_config = ConfigDict(strict=True)

    name: str = Field(description="Template name")
    content: str = Field(description="Jinja2 template content")
    variables: list[str] = Field(default_factory=list, description="Required template variables")
