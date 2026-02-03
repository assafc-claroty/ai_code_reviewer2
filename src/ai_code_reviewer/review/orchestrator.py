"""Review orchestration - main pipeline coordination.

Implements the review pipeline using dependency injection and abstractions,
following the Open/Closed Principle for extensibility to new platforms and LLMs.
"""

import uuid
from datetime import datetime
from typing import Any

import structlog

from ai_code_reviewer.context.builder import create_context_builder
from ai_code_reviewer.context.summarizer import FileSummarizer
from ai_code_reviewer.context.updater import ContextUpdater, create_context_updater
from ai_code_reviewer.llm.base import ModelClient
from ai_code_reviewer.platforms.base import CommentPublisher, ContextFetcher
from ai_code_reviewer.prompts.assembler import PromptAssembler
from ai_code_reviewer.prompts.store import PromptStore
from ai_code_reviewer.review.file_reviewer import FileReviewer, FileReviewResult
from ai_code_reviewer.review.formatter import ReviewFormatter, create_formatter
from ai_code_reviewer.review.metrics import MetricsAggregator, create_metrics_aggregator
from ai_code_reviewer.review.result_builder import create_result_builder
from ai_code_reviewer.review.synthesizer import ReviewSynthesizer, SynthesisResult
from ai_code_reviewer.schemas.context import ContextArtifact
from ai_code_reviewer.schemas.mr import MergeRequest, MergeRequestState, MRChanges, ReviewRequest
from ai_code_reviewer.schemas.review import (
    ReviewResult,
    ReviewRun,
    ReviewRunStatus,
    ReviewTrigger,
    RunMetrics,
)
from ai_code_reviewer.utils.time import SystemTimeProvider, TimeProvider
from ai_code_reviewer.utils.timing import elapsed_ms

logger = structlog.get_logger(__name__)

NON_REVIEWABLE_STATES = {MergeRequestState.CLOSED, MergeRequestState.MERGED}


class ReviewOrchestrator:
    """Orchestrates the full review pipeline.

    Uses dependency injection for all external dependencies, allowing
    the orchestrator to work with any platform (GitLab, GitHub) and
    any LLM provider (Gemini, Vertex AI, OpenAI, etc.).
    """

    def __init__(
        self,
        context_fetcher: ContextFetcher,
        model_client: ModelClient,
        comment_publisher: CommentPublisher,
        prompt_store: PromptStore,
        file_reviewer: FileReviewer | None = None,
        synthesizer: ReviewSynthesizer | None = None,
        formatter: ReviewFormatter | None = None,
        metrics_aggregator: MetricsAggregator | None = None,
        file_summarizer: FileSummarizer | None = None,
        context_updater: ContextUpdater | None = None,
        time_provider: TimeProvider | None = None,
    ) -> None:
        """Initialize orchestrator.

        Args:
            context_fetcher: Platform client for fetching MR/PR context
            model_client: LLM model client (any implementation)
            comment_publisher: Publisher for review comments
            prompt_store: Prompt configuration store
            file_reviewer: Per-file reviewer (creates default if None)
            synthesizer: Cross-file synthesizer (creates default if None)
            formatter: Review output formatter (uses default if None)
            metrics_aggregator: Metrics collection (uses default if None)
            file_summarizer: Optional file summarizer for large files (None disables)
            context_updater: Context updater for mutations (uses default if None)
            time_provider: Time provider for timestamps (uses system time if None)
        """
        self._context_fetcher = context_fetcher
        self._model = model_client
        self._publisher = comment_publisher
        self._prompt_store = prompt_store
        self._time_provider = time_provider or SystemTimeProvider()
        self._formatter = formatter or create_formatter()
        self._metrics = metrics_aggregator or create_metrics_aggregator(
            model_name=model_client.model_name
        )
        self._result_builder = create_result_builder(self._formatter)

        from ai_code_reviewer.prompts.hierarchy import PromptHierarchyResolver
        from ai_code_reviewer.prompts.parameters import PromptParameterMerger
        from ai_code_reviewer.prompts.renderer import PromptTemplateRenderer

        resolver = PromptHierarchyResolver(prompt_store)
        renderer = PromptTemplateRenderer()
        merger = PromptParameterMerger()
        self._prompt_assembler = PromptAssembler(prompt_store, resolver, renderer, merger)

        self._file_reviewer = file_reviewer or FileReviewer(model_client, self._prompt_assembler)
        self._synthesizer = synthesizer or ReviewSynthesizer(model_client, self._prompt_assembler)
        self._file_summarizer = file_summarizer
        self._context_updater = context_updater or create_context_updater()
        self._logger = logger.bind(component="ReviewOrchestrator")

    async def review(self, request: ReviewRequest) -> ReviewRun:
        """Execute full review pipeline.

        Args:
            request: Review request from webhook or manual trigger

        Returns:
            Completed review run with results
        """
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        start_time = self._time_provider.now()
        log = self._logger.bind(run_id=run_id, project_id=request.project_id, mr_iid=request.mr_iid)
        log.info("Starting review")

        run = self._create_initial_run(run_id, request, start_time)

        try:
            mr, changes = await self._fetch_mr_data(request, log)

            if not self._is_mr_reviewable(mr):
                return self._handle_skipped_review(run, mr, log)

            if not changes.changes:
                return self._handle_empty_changes(run, run_id, mr, log)

            return await self._execute_full_review(run, run_id, mr, changes, start_time, log)
        except Exception as e:
            return self._handle_review_failure(run, e, log)

    def _create_initial_run(
        self, run_id: str, request: ReviewRequest, start_time: datetime
    ) -> ReviewRun:
        """Create initial review run record."""
        return ReviewRun(
            run_id=run_id,
            mr_iid=request.mr_iid,
            project_id=request.project_id,
            mr_sha=request.sha,
            trigger=ReviewTrigger.WEBHOOK,
            status=ReviewRunStatus.RUNNING,
            created_at=start_time,
            prompt_versions={},
        )

    async def _fetch_mr_data(
        self,
        request: ReviewRequest,
        log: structlog.stdlib.BoundLogger,
    ) -> tuple[MergeRequest, MRChanges]:
        """Fetch MR details and changes."""
        log.debug("Fetching MR details")
        mr = await self._context_fetcher.get_merge_request(
            project_id=request.project_id,
            mr_iid=request.mr_iid,
        )
        log.debug("Fetching MR changes")
        changes = await self._context_fetcher.get_merge_request_changes(
            project_id=request.project_id,
            mr_iid=request.mr_iid,
        )
        return mr, changes

    def _is_mr_reviewable(self, mr: MergeRequest) -> bool:
        """Check if the MR is in a reviewable state."""
        try:
            state = MergeRequestState(mr.state)
            return state not in NON_REVIEWABLE_STATES
        except ValueError:
            return True

    def _handle_skipped_review(
        self,
        run: ReviewRun,
        mr: MergeRequest,
        log: structlog.stdlib.BoundLogger,
    ) -> ReviewRun:
        """Handle MR that should be skipped (closed/merged)."""
        log.info("Skipping review for non-open MR", state=mr.state)
        run.status = ReviewRunStatus.SKIPPED
        run.skip_reason = f"MR is {mr.state}"
        run.completed_at = self._time_provider.now()
        return run

    def _handle_empty_changes(
        self,
        run: ReviewRun,
        run_id: str,
        mr: MergeRequest,
        log: structlog.stdlib.BoundLogger,
    ) -> ReviewRun:
        """Handle MR with no changes to review."""
        log.info("No changes to review")
        return self._complete_run(
            run,
            result=self._result_builder.build_empty(run_id, mr),
            metrics=RunMetrics(
                total_duration_ms=0,
                context_build_ms=0,
                llm_call_ms=0,
                publish_ms=0,
                input_tokens=0,
                output_tokens=0,
                total_cost_usd=0.0,
                files_reviewed=0,
                findings_count=0,
            ),
        )

    async def _execute_full_review(
        self,
        run: ReviewRun,
        run_id: str,
        mr: MergeRequest,
        changes: MRChanges,
        start_time: datetime,
        log: structlog.stdlib.BoundLogger,
    ) -> ReviewRun:
        """Execute the full review pipeline for an MR with changes."""
        context, context_ms = await self._build_context(mr, changes, run_id, log)

        # Summarize large files before review
        context = await self._summarize_large_files(context, log)

        file_results, synthesis, llm_ms = await self._run_reviews(context, log)
        review_result = self._result_builder.build(run_id, mr, file_results, synthesis)

        publish_ms = await self._publish_and_measure(mr, changes, review_result, log)
        metrics = self._calculate_metrics(
            file_results, synthesis, context, context_ms, llm_ms, publish_ms, start_time
        )

        log.info(
            "Review completed",
            findings=review_result.summary.total_findings_count,
            duration_ms=metrics.total_duration_ms,
            can_merge=review_result.summary.can_merge,
        )
        return self._complete_run(run, result=review_result, metrics=metrics)

    async def _build_context(
        self,
        mr: MergeRequest,
        changes: MRChanges,
        run_id: str,
        log: structlog.stdlib.BoundLogger,
    ) -> tuple[ContextArtifact, int]:
        """Build review context and return with elapsed time."""
        log.debug("Building context")
        context_start = self._time_provider.now()
        context_builder = create_context_builder(self._context_fetcher)
        context = await context_builder.build(mr, changes, run_id)
        return context, elapsed_ms(context_start)

    async def _summarize_large_files(
        self,
        context: ContextArtifact,
        log: structlog.stdlib.BoundLogger,
    ) -> ContextArtifact:
        """Summarize large files in the context using injected summarizer.

        Files exceeding the token threshold are summarized to reduce
        context size while preserving essential review information.

        OCP: Summarization strategy is injected, not created here.
        Pass None for file_summarizer to disable summarization entirely.
        """
        if self._file_summarizer is None:
            log.debug("File summarization disabled (no summarizer injected)")
            return context

        summarized_files, count = await self._file_summarizer.summarize_files(
            context.diff_context.changed_files
        )

        if count > 0:
            log.info("Summarized large files", count=count)
            return self._context_updater.with_summarized_files(context, summarized_files)

        return context

    async def _run_reviews(
        self,
        context: ContextArtifact,
        log: structlog.stdlib.BoundLogger,
    ) -> tuple[list[FileReviewResult], SynthesisResult, int]:
        """Run file reviews and synthesis, return results with elapsed time."""
        log.debug("Reviewing files", count=len(context.diff_context.changed_files))
        llm_start = self._time_provider.now()

        file_results, file_findings_for_synthesis = await self._review_all_files(context, log)

        log.debug("Synthesizing results")
        synthesis = await self._synthesizer.synthesize(
            context_artifact=context,
            file_findings=file_findings_for_synthesis,
        )
        return file_results, synthesis, elapsed_ms(llm_start)

    async def _review_all_files(
        self,
        context: ContextArtifact,
        log: structlog.stdlib.BoundLogger,
    ) -> tuple[list[FileReviewResult], list[dict[str, Any]]]:
        """Review all changed files and collect results."""
        file_results: list[FileReviewResult] = []
        file_findings_for_synthesis: list[dict[str, Any]] = []

        for file_context in context.diff_context.changed_files:
            log.debug("Reviewing file", file=file_context.path)
            result = await self._file_reviewer.review_file(
                file_context=file_context, context_artifact=context
            )
            file_results.append(result)
            file_findings_for_synthesis.append(
                {
                    "file_path": file_context.path,
                    "findings": [f.model_dump() for f in result.findings],
                }
            )
        return file_results, file_findings_for_synthesis

    async def _publish_and_measure(
        self,
        mr: MergeRequest,
        changes: MRChanges,
        review_result: ReviewResult,
        log: structlog.stdlib.BoundLogger,
    ) -> int:
        """Publish review results and return elapsed time in ms."""
        log.debug("Publishing comments")
        publish_start = self._time_provider.now()
        await self._publish_results(mr, changes, review_result)
        return elapsed_ms(publish_start)

    def _calculate_metrics(
        self,
        file_results: list[FileReviewResult],
        synthesis: SynthesisResult,
        context: ContextArtifact,
        context_ms: int,
        llm_ms: int,
        publish_ms: int,
        start_time: datetime,
    ) -> RunMetrics:
        """Calculate run metrics using the aggregator."""
        return self._metrics.aggregate(
            file_results=file_results,
            synthesis=synthesis,
            context=context,
            context_build_ms=context_ms,
            llm_call_ms=llm_ms,
            publish_ms=publish_ms,
            total_duration_ms=elapsed_ms(start_time),
        )

    def _handle_review_failure(
        self,
        run: ReviewRun,
        error: Exception,
        log: structlog.stdlib.BoundLogger,
    ) -> ReviewRun:
        """Handle review failure and update run status."""
        log.error("Review failed", error=str(error))
        run.status = ReviewRunStatus.FAILED
        run.error = str(error)
        run.completed_at = self._time_provider.now()
        return run

    async def _publish_results(
        self, mr: MergeRequest, changes: MRChanges, result: ReviewResult
    ) -> None:
        """Publish review results using injected publisher."""
        summary_text = self._formatter.format_summary(result)
        await self._publisher.publish_summary(
            project_id=mr.project_id, mr_iid=mr.iid, summary=summary_text
        )

        if result.inline_comments and mr.diff_refs:
            diff_refs = {
                "base_sha": mr.diff_refs.base_sha,
                "start_sha": mr.diff_refs.start_sha,
                "head_sha": mr.diff_refs.head_sha,
            }
            await self._publisher.publish_inline_comments(
                project_id=mr.project_id,
                mr_iid=mr.iid,
                comments=result.inline_comments,
                diff_refs=diff_refs,
                mr_changes=changes,
            )

    def _complete_run(self, run: ReviewRun, result: ReviewResult, metrics: RunMetrics) -> ReviewRun:
        """Mark run as completed."""
        run.status = ReviewRunStatus.COMPLETED
        run.completed_at = self._time_provider.now()
        run.result = result
        run.metrics = metrics
        return run


def create_orchestrator(
    context_fetcher: ContextFetcher,
    model_client: ModelClient,
    comment_publisher: CommentPublisher,
    prompt_store: PromptStore,
    file_reviewer: FileReviewer | None = None,
    synthesizer: ReviewSynthesizer | None = None,
    formatter: ReviewFormatter | None = None,
    metrics_aggregator: MetricsAggregator | None = None,
    file_summarizer: FileSummarizer | None = None,
    context_updater: ContextUpdater | None = None,
    time_provider: TimeProvider | None = None,
) -> ReviewOrchestrator:
    """Create a review orchestrator with all dependencies.

    Factory function for creating orchestrators with dependency injection.

    Args:
        context_fetcher: Platform client for fetching context
        model_client: LLM client for reviews
        comment_publisher: Publisher for comments
        prompt_store: Prompt configuration store
        file_reviewer: Optional per-file reviewer
        synthesizer: Optional cross-file synthesizer
        formatter: Optional review formatter
        metrics_aggregator: Optional metrics aggregator
        file_summarizer: Optional file summarizer (None disables summarization)
        context_updater: Optional context updater
        time_provider: Optional time provider (uses system time if None)

    Returns:
        Configured orchestrator
    """
    return ReviewOrchestrator(
        context_fetcher=context_fetcher,
        model_client=model_client,
        comment_publisher=comment_publisher,
        prompt_store=prompt_store,
        file_reviewer=file_reviewer,
        synthesizer=synthesizer,
        formatter=formatter,
        metrics_aggregator=metrics_aggregator,
        file_summarizer=file_summarizer,
        context_updater=context_updater,
        time_provider=time_provider,
    )
