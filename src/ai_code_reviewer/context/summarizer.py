"""File summarization using LLM for large files."""

import structlog

from ai_code_reviewer.llm.base import ModelClient, ModelError, RateLimitError
from ai_code_reviewer.prompts.assembler import PromptAssembler
from ai_code_reviewer.schemas.context import ContextConfig, FileContext
from ai_code_reviewer.utils.tokens import TokenEstimator, create_token_estimator

logger = structlog.get_logger(__name__)


class FileSummarizer:
    """Summarizes large files using LLM to reduce token count.

    Uses dependency injection with ModelClient abstraction,
    allowing any LLM implementation to be used.
    """

    def __init__(
        self,
        model_client: ModelClient,
        prompt_assembler: PromptAssembler,
        config: ContextConfig | None = None,
        token_estimator: TokenEstimator | None = None,
    ) -> None:
        self._model = model_client
        self._assembler = prompt_assembler
        self._config = config or ContextConfig()
        self._token_estimator = token_estimator or create_token_estimator()
        self._logger = logger.bind(component="FileSummarizer")

    async def summarize_file(self, file_context: FileContext) -> FileContext:
        """Summarize a large file using LLM.

        Args:
            file_context: The file to summarize

        Returns:
            New FileContext with summarized content and is_summarized=True
        """
        log = self._logger.bind(file=file_context.path, language=file_context.language)
        log.info(
            "Summarizing large file",
            original_tokens=file_context.token_count,
        )

        try:
            prompt = self._assembler.assemble_summarize_prompt(file_context)
            result = await self._model.generate_text(prompt)

            new_token_count = self._token_estimator.estimate_text_tokens(result.content)
            reduction_pct = 0.0
            if file_context.token_count > 0:
                reduction_pct = round((1 - new_token_count / file_context.token_count) * 100, 1)
            log.info(
                "File summarized",
                original_tokens=file_context.token_count,
                summarized_tokens=new_token_count,
                reduction_pct=reduction_pct,
            )

            return FileContext(
                path=file_context.path,
                content=result.content,
                language=file_context.language,
                is_summarized=True,
                token_count=new_token_count,
            )
        except RateLimitError:
            raise
        except (ModelError, Exception) as e:
            log.error(
                "Failed to summarize file, keeping original",
                error=str(e),
                error_type=type(e).__name__,
            )
            return file_context

    def should_summarize(self, file_context: FileContext) -> bool:
        """Check if a file should be summarized based on config thresholds."""
        if not self._config.summarize_large_files:
            return False

        if file_context.is_summarized:
            return False

        return file_context.token_count > self._config.summarize_threshold_tokens

    async def summarize_files(
        self,
        files: list[FileContext],
    ) -> tuple[list[FileContext], int]:
        """Summarize files that exceed the threshold.

        Args:
            files: List of file contexts to potentially summarize

        Returns:
            Tuple of (processed files, count of files summarized)
        """
        result: list[FileContext] = []
        summarized_count = 0

        for file_context in files:
            if self.should_summarize(file_context):
                summarized = await self.summarize_file(file_context)
                result.append(summarized)
                if summarized.is_summarized:
                    summarized_count += 1
            else:
                result.append(file_context)

        if summarized_count > 0:
            self._logger.info(
                "Completed file summarization",
                total_files=len(files),
                summarized_count=summarized_count,
            )

        return result, summarized_count


def create_file_summarizer(
    model_client: ModelClient,
    prompt_assembler: PromptAssembler,
    config: ContextConfig | None = None,
) -> FileSummarizer:
    """Create a file summarizer instance.

    Args:
        model_client: LLM client for summarization
        prompt_assembler: Prompt assembly helper
        config: Optional context configuration

    Returns:
        Configured FileSummarizer
    """
    return FileSummarizer(
        model_client=model_client,
        prompt_assembler=prompt_assembler,
        config=config,
    )
