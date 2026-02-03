"""Review scheduler abstraction for dependency inversion."""

from abc import ABC, abstractmethod

import structlog

from ai_code_reviewer.schemas.mr import ReviewRequest

logger = structlog.get_logger(__name__)


class ReviewScheduler(ABC):
    """Abstract review scheduler.

    Allows different scheduling strategies (sync, async, task queue)
    without coupling to concrete implementations.
    """

    @abstractmethod
    async def schedule(self, request: ReviewRequest) -> None:
        """Schedule a review for execution.

        Args:
            request: Review request to schedule
        """


class SyncReviewScheduler(ReviewScheduler):
    """Synchronous review scheduler (runs immediately).

    Used for development and testing. In production, use
    TaskQueueScheduler for better scalability.
    """

    async def schedule(self, request: ReviewRequest) -> None:
        """Execute review synchronously."""
        from ai_code_reviewer.review.factory import schedule_review

        log = logger.bind(
            project_id=request.project_id,
            mr_iid=request.mr_iid,
            scheduler="sync",
        )
        log.info("Executing review synchronously")

        await schedule_review(request)


def create_scheduler() -> ReviewScheduler:
    """Create review scheduler based on configuration.

    Returns:
        Configured review scheduler
    """
    return SyncReviewScheduler()
