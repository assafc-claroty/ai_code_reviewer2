"""Jinja2 template rendering for prompts."""

# pylint: disable=missing-function-docstring,too-few-public-methods

from typing import Any

import jinja2


class PromptTemplateRenderer:
    """Renders Jinja2 templates for prompts."""

    def __init__(self) -> None:
        # Prompts are not HTML - autoescape is intentionally disabled for LLM prompts
        self._jinja_env = jinja2.Environment(  # nosec B701
            loader=jinja2.BaseLoader(),
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def render(self, template_str: str, context: dict[str, Any]) -> str:
        jinja_template = self._jinja_env.from_string(template_str)
        return jinja_template.render(**context)
