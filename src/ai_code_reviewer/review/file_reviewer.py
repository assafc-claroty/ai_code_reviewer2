"""Per-file review using LLM."""

from dataclasses import dataclass

import structlog

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    ModelClient,
    ModelError,
    RateLimitError,
    SchemaValidationError,
)
from ai_code_reviewer.prompts.assembler import PromptAssembler
from ai_code_reviewer.schemas.context import ContextArtifact, FileContext
from ai_code_reviewer.schemas.review import FileFinding, FileReviewOutput

logger = structlog.get_logger(__name__)


@dataclass
class FileReviewResult:
    """Result from reviewing a single file."""

    findings: list[FileFinding]
    input_tokens: int
    output_tokens: int


class FileReviewer:
    """Reviews individual files using LLM.

    Uses dependency injection with ModelClient abstraction,
    allowing any LLM implementation to be used.
    """

    def __init__(
        self,
        model_client: ModelClient,
        prompt_assembler: PromptAssembler,
    ) -> None:
        """Initialize file reviewer.

        Args:
            model_client: LLM model client (any implementation of ModelClient)
            prompt_assembler: Prompt assembly helper
        """
        self._model = model_client
        self._assembler = prompt_assembler
        self._logger = logger.bind(component="FileReviewer")

    async def review_file(
        self,
        file_context: FileContext,
        context_artifact: ContextArtifact,
        project_id: str | None = None,
    ) -> FileReviewResult:
        """Review a single file.

        Args:
            file_context: The file to review
            context_artifact: Full context artifact
            project_id: Optional project ID for project-specific prompts

        Returns:
            Review result with findings
        """
        log = self._logger.bind(
            file=file_context.path,
            language=file_context.language,
        )

        log.debug("Reviewing file")

        # Assemble prompt
        prompt = self._assembler.assemble_file_review_prompt(
            file_context=file_context,
            context_artifact=context_artifact,
            project_id=project_id,
        )

        # Call LLM
        try:
            result = await self._model.generate(
                prompt=prompt,
                output_schema=FileReviewOutput,
            )

            # Update file path in findings (LLM might not include it)
            findings = []
            for finding in result.content.findings:
                # Create new finding with correct file path
                findings.append(
                    FileFinding(
                        file_path=file_context.path,
                        line_start=finding.line_start,
                        line_end=finding.line_end,
                        severity=finding.severity,
                        category=finding.category,
                        message=finding.message,
                        suggestion=finding.suggestion,
                        code_snippet=finding.code_snippet,
                        is_blocking=finding.is_blocking,
                    )
                )

            log.debug(
                "File review complete",
                findings=len(findings),
                tokens=result.usage.total_tokens,
            )

            return FileReviewResult(
                findings=findings,
                input_tokens=result.usage.input_tokens,
                output_tokens=result.usage.output_tokens,
            )

        except SchemaValidationError as e:
            # LLM output didn't match expected schema - skip this file
            log.warning(
                "LLM output validation failed",
                error=str(e),
                raw_output=e.raw_output[:500] if e.raw_output else None,
            )
            return FileReviewResult(findings=[], input_tokens=0, output_tokens=0)
        except RateLimitError:
            # Let rate limit bubble up for retry at higher level
            raise
        except ContextLengthError as e:
            # File too large for context window - skip with warning
            log.warning("File too large for context", error=str(e))
            return FileReviewResult(findings=[], input_tokens=0, output_tokens=0)
        except ModelError as e:
            if e.is_retryable:
                # Let orchestrator handle retry logic
                raise
            log.error("Unretryable model error", error=str(e))
            return FileReviewResult(findings=[], input_tokens=0, output_tokens=0)
