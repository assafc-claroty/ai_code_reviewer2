"""Cross-file review synthesis."""

from dataclasses import dataclass
from typing import Any

import structlog

from ai_code_reviewer.llm.base import ModelClient
from ai_code_reviewer.prompts.assembler import PromptAssembler
from ai_code_reviewer.schemas.context import ContextArtifact
from ai_code_reviewer.schemas.review import CrossFileIssue, SynthesisOutput

logger = structlog.get_logger(__name__)


@dataclass
class SynthesisResult:
    """Result from synthesis."""

    summary: str
    risk_level: str
    can_merge: bool
    cross_file_issues: list[CrossFileIssue]
    recommendations: list[str]
    input_tokens: int
    output_tokens: int


class ReviewSynthesizer:
    """Synthesizes findings across files into project-level review.

    Uses dependency injection with ModelClient abstraction,
    allowing any LLM implementation to be used.
    """

    def __init__(
        self,
        model_client: ModelClient,
        prompt_assembler: PromptAssembler,
    ) -> None:
        """Initialize synthesizer.

        Args:
            model_client: LLM model client (any implementation of ModelClient)
            prompt_assembler: Prompt assembly helper
        """
        self._model = model_client
        self._assembler = prompt_assembler
        self._logger = logger.bind(component="ReviewSynthesizer")

    async def synthesize(
        self,
        context_artifact: ContextArtifact,
        file_findings: list[dict[str, Any]],
        project_id: str | None = None,
    ) -> SynthesisResult:
        """Synthesize findings into project-level review.

        Args:
            context_artifact: Full context artifact
            file_findings: Per-file findings from individual reviews
            project_id: Optional project ID for project-specific prompts

        Returns:
            Synthesis result
        """
        log = self._logger.bind(
            files=len(file_findings),
            total_findings=sum(len(f.get("findings", [])) for f in file_findings),
        )

        log.debug("Synthesizing review")

        # Assemble synthesis prompt
        prompt = self._assembler.assemble_synthesis_prompt(
            context_artifact=context_artifact,
            file_findings=file_findings,
            project_id=project_id,
        )

        try:
            # Call LLM
            result = await self._model.generate(
                prompt=prompt,
                output_schema=SynthesisOutput,
            )

            output = result.content

            log.debug(
                "Synthesis complete",
                risk_level=output.risk_level,
                can_merge=output.can_merge,
                cross_file_issues=len(output.cross_file_issues),
            )

            return SynthesisResult(
                summary=output.summary,
                risk_level=output.risk_level.value,
                can_merge=output.can_merge,
                cross_file_issues=output.cross_file_issues,
                recommendations=output.recommendations,
                input_tokens=result.usage.input_tokens,
                output_tokens=result.usage.output_tokens,
            )

        except Exception as e:
            log.error("Synthesis failed", error=str(e))
            # Return safe defaults on failure
            return SynthesisResult(
                summary="Review synthesis failed. Please review findings manually.",
                risk_level="medium",
                can_merge=False,
                cross_file_issues=[],
                recommendations=["Manual review recommended due to synthesis failure."],
                input_tokens=0,
                output_tokens=0,
            )
