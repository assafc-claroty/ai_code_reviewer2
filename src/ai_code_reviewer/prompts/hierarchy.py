"""Prompt hierarchy resolution."""

# pylint: disable=missing-function-docstring

from ai_code_reviewer.prompts.store import PromptStore
from ai_code_reviewer.schemas.prompts import PromptConfig


class PromptHierarchyResolver:
    """Resolves prompt hierarchy: global → project → language → path."""

    def __init__(self, store: PromptStore) -> None:
        self._store = store

    def resolve_file_review_hierarchy(
        self,
        language: str,
        project_id: str | None = None,
    ) -> list[PromptConfig]:
        prompts: list[PromptConfig] = []

        base_prompt = self._store.get_base_prompt()
        prompts.append(base_prompt)

        if project_id:
            project_prompt = self._store.get_project_prompt(project_id)
            if project_prompt:
                prompts.append(project_prompt)

        lang_prompt = self._store.get_language_prompt(language)
        if lang_prompt:
            prompts.append(lang_prompt)

        return prompts

    def resolve_synthesis_hierarchy(
        self,
        project_id: str | None = None,
    ) -> list[PromptConfig]:
        prompts: list[PromptConfig] = []

        synthesis_prompt = self._store.get_synthesis_prompt()
        prompts.append(synthesis_prompt)

        if project_id:
            project_prompt = self._store.get_project_prompt(project_id)
            if project_prompt:
                prompts.append(project_prompt)

        return prompts

    def resolve_summarize_hierarchy(self) -> list[PromptConfig]:
        prompts: list[PromptConfig] = []

        summarize_prompt = self._store.get_summarize_prompt()
        prompts.append(summarize_prompt)

        return prompts
