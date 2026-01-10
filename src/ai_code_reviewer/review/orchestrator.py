"""Review orchestration - main pipeline coordination.

Implements the review pipeline using dependency injection and abstractions,
following the Open/Closed Principle for extensibility to new platforms and LLMs.
"""

import uuid
from datetime import UTC, datetime

import structlog

from ai_code_reviewer.context.builder import create_context_builder
from ai_code_reviewer.llm.base import ModelClient
from ai_code_reviewer.platforms.base import CommentPublisher, ContextFetcher
from ai_code_reviewer.prompts.assembler import PromptAssembler
from ai_code_reviewer.prompts.store import PromptStore
from ai_code_reviewer.review.file_reviewer import FileReviewer
from ai_code_reviewer.review.formatter import ReviewFormatter, create_formatter
from ai_code_reviewer.review.metrics import MetricsAggregator, create_metrics_aggregator
from ai_code_reviewer.review.synthesizer import ReviewSynthesizer
from ai_code_reviewer.schemas.mr import MergeRequest, ReviewRequest
from ai_code_reviewer.schemas.review import (
    InlineComment,
    ReviewResult,
    ReviewRun,
    ReviewRunStatus,
    ReviewSummary,
    ReviewTrigger,
    RunMetrics,
    Severity,
)
from ai_code_reviewer.utils.timing import elapsed_ms

logger = structlog.get_logger(__name__)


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
        formatter: ReviewFormatter | None = None,
        metrics_aggregator: MetricsAggregator | None = None,
    ) -> None:
        """Initialize orchestrator.

        Args:
            context_fetcher: Platform client for fetching MR/PR context
            model_client: LLM model client (any implementation)
            comment_publisher: Publisher for review comments
            prompt_store: Prompt configuration store
            formatter: Review output formatter (uses default if None)
            metrics_aggregator: Metrics collection (uses default if None)
        """
        self._context_fetcher = context_fetcher
        self._model = model_client
        self._publisher = comment_publisher
        self._prompt_store = prompt_store
        self._formatter = formatter or create_formatter()
        self._metrics = metrics_aggregator or create_metrics_aggregator(
            model_name=model_client.model_name
        )
        self._logger = logger.bind(component="ReviewOrchestrator")

    async def review(self, request: ReviewRequest) -> ReviewRun:
        """Execute full review pipeline.

        Args:
            request: Review request from webhook or manual trigger

        Returns:
            Completed review run with results
        """
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        start_time = datetime.now(UTC)

        log = self._logger.bind(
            run_id=run_id,
            project_id=request.project_id,
            mr_iid=request.mr_iid,
        )

        log.info("Starting review")

        # Initialize run
        run = ReviewRun(
            run_id=run_id,
            mr_iid=request.mr_iid,
            project_id=request.project_id,
            mr_sha=request.sha,
            trigger=ReviewTrigger.WEBHOOK,
            status=ReviewRunStatus.RUNNING,
            created_at=start_time,
            prompt_versions={},
        )

        try:
            # 1. Fetch MR details
            log.debug("Fetching MR details")
            mr = await self._context_fetcher.get_merge_request(
                project_id=request.project_id,
                mr_iid=request.mr_iid,
            )

            # 2. Fetch MR changes
            log.debug("Fetching MR changes")
            changes = await self._context_fetcher.get_merge_request_changes(
                project_id=request.project_id,
                mr_iid=request.mr_iid,
            )

            if not changes.changes:
                log.info("No changes to review")
                return self._complete_run(
                    run,
                    result=self._empty_result(run_id, mr),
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

            # 3. Build context
            log.debug("Building context")
            context_start = datetime.now(UTC)
            context_builder = create_context_builder(self._context_fetcher)
            context = await context_builder.build(mr, changes, run_id)
            context_ms = elapsed_ms(context_start)

            # 4. Create reviewers
            prompt_assembler = PromptAssembler(self._prompt_store)
            file_reviewer = FileReviewer(self._model, prompt_assembler)
            synthesizer = ReviewSynthesizer(self._model, prompt_assembler)

            # 5. Review each file
            log.debug("Reviewing files", count=len(context.diff_context.changed_files))
            llm_start = datetime.now(UTC)

            file_results = []
            file_findings_for_synthesis = []

            for file_context in context.diff_context.changed_files:
                log.debug("Reviewing file", file=file_context.path)

                result = await file_reviewer.review_file(
                    file_context=file_context,
                    context_artifact=context,
                )

                file_results.append(result)
                file_findings_for_synthesis.append(
                    {
                        "file_path": file_context.path,
                        "findings": [f.model_dump() for f in result.findings],
                    }
                )

            # 6. Synthesize results
            log.debug("Synthesizing results")
            synthesis = await synthesizer.synthesize(
                context_artifact=context,
                file_findings=file_findings_for_synthesis,
            )

            llm_ms = elapsed_ms(llm_start)

            # 7. Build review result
            all_findings = [f for r in file_results for f in r.findings]

            summary = ReviewSummary(
                executive_summary=synthesis.summary,
                risk_level=Severity(synthesis.risk_level),
                can_merge=synthesis.can_merge,
                blocking_issues_count=sum(1 for f in all_findings if f.is_blocking),
                total_findings_count=len(all_findings),
                recommendations=synthesis.recommendations,
            )

            # Convert findings to inline comments using formatter
            inline_comments = [
                InlineComment(
                    file_path=f.file_path,
                    line=f.line_start,
                    body=self._formatter.format_inline_comment(f),
                    finding_id=f"{run_id}_{i}",
                )
                for i, f in enumerate(all_findings)
            ]

            review_result = ReviewResult(
                run_id=run_id,
                mr_iid=mr.iid,
                project_id=mr.project_id,
                created_at=datetime.now(UTC),
                summary=summary,
                file_findings=all_findings,
                cross_file_issues=synthesis.cross_file_issues,
                inline_comments=inline_comments,
            )

            # 8. Publish comments
            log.debug("Publishing comments")
            publish_start = datetime.now(UTC)
            await self._publish_results(mr, review_result)
            publish_ms = elapsed_ms(publish_start)

            # Calculate metrics using aggregator
            total_duration_ms = elapsed_ms(start_time)

            metrics = self._metrics.aggregate(
                file_results=file_results,
                synthesis=synthesis,
                context=context,
                context_build_ms=context_ms,
                llm_call_ms=llm_ms,
                publish_ms=publish_ms,
                total_duration_ms=total_duration_ms,
            )

            log.info(
                "Review completed",
                findings=len(all_findings),
                duration_ms=total_duration_ms,
                can_merge=summary.can_merge,
            )

            return self._complete_run(run, result=review_result, metrics=metrics)

        except Exception as e:
            log.error("Review failed", error=str(e))
            run.status = ReviewRunStatus.FAILED
            run.error = str(e)
            run.completed_at = datetime.now(UTC)
            return run

    async def _publish_results(
        self,
        mr: MergeRequest,
        result: ReviewResult,
    ) -> None:
        """Publish review results using injected publisher."""
        # Publish summary using formatter
        summary_text = self._formatter.format_summary(result)
        await self._publisher.publish_summary(
            project_id=mr.project_id,
            mr_iid=mr.iid,
            summary=summary_text,
        )

        # Publish inline comments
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
            )

    def _empty_result(self, run_id: str, mr: MergeRequest) -> ReviewResult:
        """Create an empty result for MRs with no changes."""
        return ReviewResult(
            run_id=run_id,
            mr_iid=mr.iid,
            project_id=mr.project_id,
            created_at=datetime.now(UTC),
            summary=ReviewSummary(
                executive_summary="No changes to review.",
                risk_level=Severity.INFO,
                can_merge=True,
                blocking_issues_count=0,
                total_findings_count=0,
                recommendations=[],
            ),
            file_findings=[],
            cross_file_issues=[],
            inline_comments=[],
        )

    def _complete_run(
        self,
        run: ReviewRun,
        result: ReviewResult,
        metrics: RunMetrics,
    ) -> ReviewRun:
        """Mark run as completed."""
        run.status = ReviewRunStatus.COMPLETED
        run.completed_at = datetime.now(UTC)
        run.result = result
        run.metrics = metrics
        return run


def create_orchestrator(
    context_fetcher: ContextFetcher,
    model_client: ModelClient,
    comment_publisher: CommentPublisher,
    prompt_store: PromptStore,
    formatter: ReviewFormatter | None = None,
    metrics_aggregator: MetricsAggregator | None = None,
) -> ReviewOrchestrator:
    """Create a review orchestrator with all dependencies.

    Factory function for creating orchestrators with dependency injection.

    Args:
        context_fetcher: Platform client for fetching context
        model_client: LLM client for reviews
        comment_publisher: Publisher for comments
        prompt_store: Prompt configuration store
        formatter: Optional review formatter
        metrics_aggregator: Optional metrics aggregator

    Returns:
        Configured orchestrator
    """
    return ReviewOrchestrator(
        context_fetcher=context_fetcher,
        model_client=model_client,
        comment_publisher=comment_publisher,
        prompt_store=prompt_store,
        formatter=formatter,
        metrics_aggregator=metrics_aggregator,
    )


async def schedule_review(request: ReviewRequest) -> None:
    """Schedule a review (called from webhook handler).

    This is a simple implementation that runs synchronously.
    In production, this would push to a task queue.

    Uses ReviewServiceFactory for clean dependency injection.
    """
    from ai_code_reviewer.review.factory import ReviewServiceFactory

    log = logger.bind(
        project_id=request.project_id,
        mr_iid=request.mr_iid,
    )

    log.info("Executing scheduled review")

    await ReviewServiceFactory.create_and_run_gitlab_review(request)
