"""REST API routes."""

from datetime import UTC, datetime
from typing import Any

import structlog
from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from ai_code_reviewer.api.dependencies import ConfigDep
from ai_code_reviewer.config import get_settings
from ai_code_reviewer.schemas.mr import ReviewRequest
from ai_code_reviewer.schemas.validation import ValidationReport

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["api"])


class ManualReviewRequest(BaseModel):
    """Request body for manual review trigger."""

    platform: str = Field(default="gitlab", description="Platform (gitlab, github)")
    project_id: int = Field(description="Project ID")
    mr_iid: int = Field(description="MR internal ID")
    force: bool = Field(default=False, description="Force re-review")


class ReviewResponse(BaseModel):
    """Response for review operations."""

    run_id: str
    status: str
    message: str | None = None


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    version: str
    timestamp: str


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint."""
    from ai_code_reviewer import __version__

    return HealthResponse(
        status="healthy",
        version=__version__,
        timestamp=datetime.now(UTC).isoformat(),
    )


@router.get("/health/validation", response_model=ValidationReport)
async def validation_check(config: ConfigDep) -> ValidationReport:
    """Run API key and token validation on demand."""
    from ai_code_reviewer.startup.validation import StartupValidator

    validator = StartupValidator(config)
    return await validator.validate_all()


@router.post("/review", response_model=ReviewResponse)
async def trigger_review(
    request: ManualReviewRequest,
    background_tasks: BackgroundTasks,
) -> ReviewResponse:
    """Manually trigger a code review.

    This endpoint allows triggering a review without a webhook event.
    Useful for testing and manual re-reviews.
    """
    log = logger.bind(
        platform=request.platform,
        project_id=request.project_id,
        mr_iid=request.mr_iid,
    )

    if request.platform not in ("gitlab", "github"):
        raise HTTPException(status_code=400, detail="Invalid platform")

    log.info("Manual review triggered")

    # Create a review request
    # In a real scenario, we'd fetch MR details first
    import uuid

    run_id = f"run_manual_{uuid.uuid4().hex[:8]}"

    review_request = ReviewRequest(
        platform=request.platform,
        project_id=request.project_id,
        mr_iid=request.mr_iid,
        project_path="unknown",  # Would be fetched
        action="manual",
        sha="unknown",  # Would be fetched
        source_branch="unknown",
        target_branch="unknown",
        title="Manual Review",
        author_username="unknown",
        force=request.force,
    )

    # Schedule review
    from ai_code_reviewer.review.factory import schedule_review

    background_tasks.add_task(schedule_review, review_request)

    return ReviewResponse(
        run_id=run_id,
        status="pending",
        message="Review scheduled",
    )


@router.get("/runs/{run_id}")
async def get_run_status(run_id: str) -> dict[str, Any]:
    """Get the status of a review run.

    NOTE: This is a placeholder. In production, this would query the database.
    """
    # Placeholder - would query database
    return {
        "run_id": run_id,
        "status": "unknown",
        "message": "Run status lookup not yet implemented",
    }


@router.get("/prompts")
async def list_prompts() -> dict[str, Any]:
    """List available prompts."""
    from ai_code_reviewer.prompts.store import PromptStore

    settings = get_settings()
    store = PromptStore(settings.prompts_dir)
    store.load_all()

    versions = store.list_prompts()

    return {
        "prompts": [
            {
                "id": v.id,
                "version": v.version,
                "type": v.type,
                "language": v.language,
            }
            for v in versions
        ]
    }
