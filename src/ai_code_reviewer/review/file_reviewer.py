"""Per-file review using LLM."""

from dataclasses import dataclass

import structlog
import structlog.stdlib

from ai_code_reviewer.llm.base import (
    ContextLengthError,
    GenerationResult,
    ModelClient,
    ModelError,
    OutputTruncatedError,
    RateLimitError,
    SchemaValidationError,
)
from ai_code_reviewer.prompts.assembler import PromptAssembler
from ai_code_reviewer.review.validators import salvage_findings_from_raw_output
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
        """Review a single file."""
        log = self._logger.bind(file=file_context.path, language=file_context.language)
        log.debug("Reviewing file")

        prompt = self._assembler.assemble_file_review_prompt(
            file_context=file_context, context_artifact=context_artifact, project_id=project_id
        )

        try:
            result = await self._model.generate(prompt=prompt, output_schema=FileReviewOutput)
            return self._build_result(file_context, result, log)
        except (SchemaValidationError, ContextLengthError, OutputTruncatedError) as e:
            return self._handle_recoverable_error(e, log, file_context.path)
        except RateLimitError:
            raise
        except ModelError as e:
            return self._handle_model_error(e, log)

    def _build_result(
        self,
        file_context: FileContext,
        result: GenerationResult[FileReviewOutput],
        log: "structlog.stdlib.BoundLogger",
    ) -> FileReviewResult:
        """Build review result from LLM response."""
        findings = [self._map_finding(f, file_context.path) for f in result.content.findings]

        log.debug("File review complete", findings=len(findings), tokens=result.usage.total_tokens)

        return FileReviewResult(
            findings=findings,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
        )

    def _map_finding(self, finding: FileFinding, file_path: str) -> FileFinding:
        """Map LLM finding to domain model with correct file path."""
        return FileFinding(
            file_path=file_path,
            line_start=finding.line_start,
            line_end=finding.line_end,
            severity=finding.severity,
            category=finding.category,
            message=finding.message,
            suggestion=finding.suggestion,
            code_snippet=finding.code_snippet,
            is_blocking=finding.is_blocking,
        )

    def _handle_recoverable_error(
        self,
        error: SchemaValidationError | ContextLengthError | OutputTruncatedError,
        log: "structlog.stdlib.BoundLogger",
        file_path: str,
    ) -> FileReviewResult:
        """Handle errors that should skip the file without failing."""
        if isinstance(error, OutputTruncatedError):
            log.warning(
                "LLM output truncated",
                error=str(error),
                finish_reason=error.finish_reason,
                raw_output=error.raw_output[:500] if error.raw_output else None,
            )
            # Try to salvage findings from truncated output
            if error.raw_output:
                return self._salvage_findings(error.raw_output, file_path, log)
        elif isinstance(error, SchemaValidationError):
            log.warning(
                "LLM output validation failed",
                error=str(error),
                raw_output=error.raw_output[:500] if error.raw_output else None,
            )
            # Try to salvage valid findings from raw output
            if error.raw_output:
                return self._salvage_findings(error.raw_output, file_path, log)
        else:
            log.warning("File too large for context", error=str(error))
        return FileReviewResult(findings=[], input_tokens=0, output_tokens=0)

    def _salvage_findings(
        self,
        raw_output: str,
        file_path: str,
        log: "structlog.stdlib.BoundLogger",
    ) -> FileReviewResult:
        """Attempt to salvage valid findings from raw LLM output."""
        salvaged = salvage_findings_from_raw_output(raw_output)
        if salvaged:
            # Ensure file_path is correct on all salvaged findings
            findings = [self._map_finding(f, file_path) for f in salvaged]
            log.info("Salvaged findings from invalid output", count=len(findings))
            return FileReviewResult(findings=findings, input_tokens=0, output_tokens=0)
        return FileReviewResult(findings=[], input_tokens=0, output_tokens=0)

    def _handle_model_error(
        self,
        error: ModelError,
        log: "structlog.stdlib.BoundLogger",
    ) -> FileReviewResult:
        """Handle model errors - re-raise if retryable, skip otherwise."""
        if error.is_retryable:
            raise error
        log.error("Unretryable model error", error=str(error))
        return FileReviewResult(findings=[], input_tokens=0, output_tokens=0)
