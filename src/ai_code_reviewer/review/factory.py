"""Review service factory.

Single responsibility: wire up review services with their dependencies
for different platforms.
"""

from typing import TYPE_CHECKING

import structlog

from ai_code_reviewer.config import Settings, get_settings
from ai_code_reviewer.schemas.mr import ReviewRequest

if TYPE_CHECKING:
    from ai_code_reviewer.schemas.review import ReviewRun
from ai_code_reviewer.llm.base import ModelClient
from ai_code_reviewer.llm.factory import create_model_client
from ai_code_reviewer.platforms.base import CommentPublisher, ContextFetcher
from ai_code_reviewer.platforms.gitlab.client import GitLabClient
from ai_code_reviewer.platforms.gitlab.publisher import GitLabPublisher
from ai_code_reviewer.prompts.store import PromptStore
from ai_code_reviewer.review.formatter import ReviewFormatter, create_formatter
from ai_code_reviewer.review.metrics import MetricsAggregator, create_metrics_aggregator
from ai_code_reviewer.review.orchestrator import ReviewOrchestrator

logger = structlog.get_logger(__name__)


class ReviewServiceComponents:
    """Container for review service components.

    Holds all dependencies needed for a review orchestrator,
    providing proper lifecycle management.
    """

    def __init__(
        self,
        context_fetcher: ContextFetcher,
        model_client: ModelClient,
        comment_publisher: CommentPublisher,
        prompt_store: PromptStore,
        formatter: ReviewFormatter,
        metrics_aggregator: MetricsAggregator,
    ) -> None:
        """Initialize service components.

        Args:
            context_fetcher: Platform client for fetching MR/PR context
            model_client: LLM model client
            comment_publisher: Publisher for review comments
            prompt_store: Prompt configuration store
            formatter: Review output formatter
            metrics_aggregator: Metrics collection and cost estimation
        """
        self.context_fetcher = context_fetcher
        self.model_client = model_client
        self.comment_publisher = comment_publisher
        self.prompt_store = prompt_store
        self.formatter = formatter
        self.metrics_aggregator = metrics_aggregator

    async def close(self) -> None:
        """Clean up all resources."""
        if hasattr(self.context_fetcher, "close"):
            await self.context_fetcher.close()
        if hasattr(self.model_client, "close"):
            await self.model_client.close()


class ReviewServiceFactory:
    """Factory for creating review services.

    Single responsibility: wire up review orchestrators with
    platform-specific dependencies.
    """

    @classmethod
    def create_gitlab_components(
        cls,
        settings: Settings | None = None,
    ) -> ReviewServiceComponents:
        """Create components for GitLab review.

        Args:
            settings: Application settings (uses defaults if None)

        Returns:
            Container with all configured components
        """
        settings = settings or get_settings()

        # Create GitLab client
        gitlab_client = GitLabClient(
            base_url=settings.gitlab_url,
            token=settings.gitlab_token.get_secret_value(),
        )

        # Create LLM client
        model_client = create_model_client(settings, model_type="fast")

        # Create publisher
        comment_publisher = GitLabPublisher(client=gitlab_client)

        # Load prompts
        prompt_store = PromptStore(settings.prompts_dir)
        prompt_store.load_all()

        # Create formatter and metrics
        formatter = create_formatter()
        metrics_aggregator = create_metrics_aggregator(model_name=model_client.model_name)

        return ReviewServiceComponents(
            context_fetcher=gitlab_client,
            model_client=model_client,
            comment_publisher=comment_publisher,
            prompt_store=prompt_store,
            formatter=formatter,
            metrics_aggregator=metrics_aggregator,
        )

    @classmethod
    def create_gitlab_orchestrator(
        cls,
        settings: Settings | None = None,
    ) -> tuple[ReviewOrchestrator, ReviewServiceComponents]:
        """Create a complete GitLab review orchestrator.

        Args:
            settings: Application settings (uses defaults if None)

        Returns:
            Tuple of (orchestrator, components) - components for lifecycle management
        """
        components = cls.create_gitlab_components(settings)

        orchestrator = ReviewOrchestrator(
            context_fetcher=components.context_fetcher,
            model_client=components.model_client,
            comment_publisher=components.comment_publisher,
            prompt_store=components.prompt_store,
            formatter=components.formatter,
            metrics_aggregator=components.metrics_aggregator,
        )

        return orchestrator, components

    @classmethod
    async def create_and_run_gitlab_review(
        cls,
        request: "ReviewRequest",
        settings: Settings | None = None,
    ) -> "ReviewRun":
        """Create orchestrator, run review, and clean up.

        Convenience method that handles the full lifecycle.

        Args:
            request: Review request
            settings: Application settings

        Returns:
            Completed review run
        """

        log = logger.bind(
            project_id=request.project_id,
            mr_iid=request.mr_iid,
        )

        log.info("Creating GitLab review orchestrator")

        orchestrator, components = cls.create_gitlab_orchestrator(settings)

        try:
            run = await orchestrator.review(request)

            log.info(
                "Review completed",
                run_id=run.run_id,
                status=run.status.value,
                findings=run.metrics.findings_count if run.metrics else 0,
            )

            return run

        except Exception as e:
            log.error("Review failed", error=str(e))
            raise

        finally:
            await components.close()


async def schedule_review(request: ReviewRequest) -> None:
    """Schedule a review (called from webhook handler).

    This is a simple implementation that runs synchronously.
    In production, this would push to a task queue.

    Uses ReviewServiceFactory for clean dependency injection.

    Args:
        request: Review request from webhook
    """
    log = logger.bind(
        project_id=request.project_id,
        mr_iid=request.mr_iid,
    )

    log.info("Executing scheduled review")

    await ReviewServiceFactory.create_and_run_gitlab_review(request)
