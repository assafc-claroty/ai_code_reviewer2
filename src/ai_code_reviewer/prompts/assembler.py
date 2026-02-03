"""Prompt assembly and composition."""

# pylint: disable=missing-function-docstring

from pathlib import Path
from typing import Any

import structlog

from ai_code_reviewer.prompts.hierarchy import PromptHierarchyResolver
from ai_code_reviewer.prompts.parameters import PromptParameterMerger
from ai_code_reviewer.prompts.renderer import PromptTemplateRenderer
from ai_code_reviewer.prompts.store import PromptStore
from ai_code_reviewer.schemas.context import ContextArtifact, FileContext
from ai_code_reviewer.schemas.prompts import (
    AssembledPrompt,
    PromptConfig,
)

logger = structlog.get_logger(__name__)

# Default user prompt templates (used when not overridden in YAML config)
DEFAULT_FILE_REVIEW_TEMPLATE = """## Merge Request Context
- Title: {{ mr.title }}
- Author: @{{ mr.author }}
- Source Branch: {{ mr.source_branch }} → {{ mr.target_branch }}
{% if mr.description %}
- Description: {{ mr.description }}
{% endif %}
{% if mr.labels %}
- Labels: {{ mr.labels | join(', ') }}
{% endif %}

## Repository Context
{% if repo.readme %}
### README Summary
{{ repo.readme[:1000] }}{% if repo.readme|length > 1000 %}...{% endif %}
{% endif %}

## File Under Review
- Path: {{ file.path }}
- Language: {{ file.language }}

### File Content
```{{ file.language }}
{{ file.content }}
```

{% if related_imports %}
## Related Imports
{% for imp in related_imports %}
### {{ imp.path }}
```{{ imp.language }}
{{ imp.content[:500] }}{% if imp.content|length > 500 %}...{% endif %}
```
{% endfor %}
{% endif %}

## Instructions
Review the file above and identify:
1. Correctness issues, bugs, or logic errors
2. Security vulnerabilities or unsafe patterns
3. Performance concerns
4. Maintainability and code style issues
5. Missing error handling or edge cases

Return findings as JSON matching the output schema.
"""

DEFAULT_SYNTHESIS_TEMPLATE = """## Merge Request
- Title: {{ mr.title }}
- Author: @{{ mr.author }}
- Changed Files: {{ diff.total_files }}
- Lines: +{{ diff.total_additions }} / -{{ diff.total_deletions }}

## Files Changed
{% for file in diff.changed_files %}
- {{ file.path }} ({{ file.language }})
{% endfor %}

## Individual File Findings
{% for finding_set in findings %}
### {{ finding_set.file_path }}
{% for finding in finding_set.findings %}
- [{{ finding.severity }}] {{ finding.category }}: {{ finding.message }}
  Line {{ finding.line_start }}-{{ finding.line_end }}
{% endfor %}
{% endfor %}

## Instructions
Based on the individual file reviews above:
1. Identify cross-file issues (API mismatches, inconsistencies, architectural problems)
2. Assess overall risk level
3. Provide merge recommendation
4. List key recommendations

Return analysis as JSON matching the output schema.
"""

DEFAULT_SUMMARIZE_TEMPLATE = """## File to Summarize
- Path: {{ file.path }}
- Language: {{ file.language }}
- Token Count: {{ file.token_count }}

### File Content
```{{ file.language }}
{{ file.content }}
```

## Instructions
Create a concise summary of this file that preserves the essential information
needed for code review. Focus on:
1. The file's main purpose and responsibility
2. Key classes, functions, and their signatures
3. Important dependencies and integrations
4. Critical logic flows or algorithms
5. Potential areas of concern for reviewers

Output the summary in markdown format.
"""


class PromptAssembler:
    """Assembles prompts from hierarchy: global -> project -> language -> path."""

    def __init__(
        self,
        store: PromptStore,
        resolver: PromptHierarchyResolver,
        renderer: PromptTemplateRenderer,
        merger: PromptParameterMerger,
    ) -> None:
        self._store = store
        self._resolver = resolver
        self._renderer = renderer
        self._merger = merger
        self._logger = logger.bind(component="PromptAssembler")

    def assemble_file_review_prompt(
        self,
        file_context: FileContext,
        context_artifact: ContextArtifact,
        project_id: str | None = None,
        path_prefix: str | None = None,
    ) -> AssembledPrompt:
        self._logger.debug(
            "Assembling file review prompt",
            file=file_context.path,
            language=file_context.language,
        )

        prompts = self._resolver.resolve_file_review_hierarchy(
            language=file_context.language,
            project_id=project_id,
        )
        versions = {p.id: p.version for p in prompts}

        system_prompt = self._build_system_prompt(prompts, path_prefix)

        user_prompt = self._build_user_prompt(
            prompts=prompts,
            default_template=DEFAULT_FILE_REVIEW_TEMPLATE,
            context={
                "mr": context_artifact.mr_metadata,
                "repo": context_artifact.repo_context,
                "file": file_context,
                "related_imports": context_artifact.related_context.imports[:3],
            },
        )

        parameters = self._merger.merge(prompts)
        output_schema = self._get_output_schema(prompts)

        return AssembledPrompt(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            parameters=parameters,
            prompt_versions=versions,
            output_schema=output_schema,
        )

    def assemble_synthesis_prompt(
        self,
        context_artifact: ContextArtifact,
        file_findings: list[dict[str, Any]],
        project_id: str | None = None,
    ) -> AssembledPrompt:
        self._logger.debug(
            "Assembling synthesis prompt",
            num_files=len(file_findings),
        )

        prompts = self._resolver.resolve_synthesis_hierarchy(project_id=project_id)
        versions = {p.id: p.version for p in prompts}

        system_prompt = self._build_system_prompt(prompts)
        user_prompt = self._build_user_prompt(
            prompts=prompts,
            default_template=DEFAULT_SYNTHESIS_TEMPLATE,
            context={
                "mr": context_artifact.mr_metadata,
                "diff": context_artifact.diff_context,
                "findings": file_findings,
            },
        )

        parameters = self._merger.merge(prompts)
        output_schema = self._get_output_schema(prompts)

        return AssembledPrompt(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            parameters=parameters,
            prompt_versions=versions,
            output_schema=output_schema,
        )

    def assemble_summarize_prompt(
        self,
        file_context: FileContext,
    ) -> AssembledPrompt:
        self._logger.debug(
            "Assembling summarize prompt",
            file=file_context.path,
            language=file_context.language,
            tokens=file_context.token_count,
        )

        prompts = self._resolver.resolve_summarize_hierarchy()
        versions = {p.id: p.version for p in prompts}

        system_prompt = self._build_system_prompt(prompts)
        user_prompt = self._build_user_prompt(
            prompts=prompts,
            default_template=DEFAULT_SUMMARIZE_TEMPLATE,
            context={"file": file_context},
        )

        parameters = self._merger.merge(prompts)

        return AssembledPrompt(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            parameters=parameters,
            prompt_versions=versions,
            output_schema=None,
        )

    def _build_system_prompt(
        self,
        prompts: list[PromptConfig],
        path_prefix: str | None = None,
    ) -> str:
        """Build system prompt from prompt hierarchy."""
        sections: list[str] = []

        for prompt in prompts:
            # Add system prompt content
            if prompt.system_prompt:
                sections.append(prompt.system_prompt)

            # Add context injection
            if prompt.context_injection:
                sections.append(prompt.context_injection)

            # Add path-specific overrides
            if path_prefix and prompt.path_overrides:
                for prefix, override in prompt.path_overrides.items():
                    if path_prefix.startswith(prefix) and override.extra_rules:
                        sections.append(
                            f"\n## Path-Specific Rules ({prefix})\n{override.extra_rules}"
                        )

        return "\n\n".join(sections)

    def _build_user_prompt(
        self,
        prompts: list[PromptConfig],
        default_template: str,
        context: dict[str, Any],
    ) -> str:
        template_str = default_template
        for prompt in reversed(prompts):
            if prompt.user_prompt_template:
                template_str = prompt.user_prompt_template
                self._logger.debug(
                    "Using custom user_prompt_template from config",
                    prompt_id=prompt.id,
                )
                break

        return self._renderer.render(template_str, context)

    def _get_output_schema(self, prompts: list[PromptConfig]) -> dict[str, Any] | None:
        """Get output schema from prompts (last one wins)."""
        for prompt in reversed(prompts):
            if prompt.output_schema:
                return prompt.output_schema
        return None


def create_assembler(prompts_dir: Path) -> PromptAssembler:
    """Create a prompt assembler with loaded prompts.

    Args:
        prompts_dir: Directory containing prompt configs

    Returns:
        Configured prompt assembler
    """
    store = PromptStore(prompts_dir)
    store.load_all()

    resolver = PromptHierarchyResolver(store)
    renderer = PromptTemplateRenderer()
    merger = PromptParameterMerger()

    return PromptAssembler(store, resolver, renderer, merger)
