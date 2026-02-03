"""Prompt parameter merging."""

# pylint: disable=missing-function-docstring,too-few-public-methods

from typing import Any

from ai_code_reviewer.schemas.prompts import PromptConfig, PromptParameters


class PromptParameterMerger:
    """Merges parameters from prompt hierarchy."""

    def merge(self, prompts: list[PromptConfig]) -> PromptParameters:
        defaults = PromptParameters()
        defaults_dict = defaults.model_dump()
        merged_overrides: dict[str, Any] = {}

        for prompt in prompts:
            params_dict = prompt.parameters.model_dump()
            for key, value in params_dict.items():
                if value != defaults_dict[key]:
                    merged_overrides[key] = value

        return PromptParameters(**merged_overrides) if merged_overrides else defaults
