"""Webhook receiver endpoints."""

import json
from typing import Any

import structlog
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request

from ai_code_reviewer.config import get_settings
from ai_code_reviewer.platforms.gitlab.webhook import GitLabWebhookParser

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/gitlab")
async def gitlab_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_gitlab_token: str | None = Header(default=None),
    x_gitlab_event: str | None = Header(default=None),
) -> dict[str, Any]:
    """Receive GitLab webhook events.

    Handles merge request events and schedules reviews.
    """
    settings = get_settings()
    log = logger.bind(event_type=x_gitlab_event)

    # Get raw body for signature verification
    await request.body()

    # Verify webhook secret if configured
    if settings.gitlab_webhook_secret:
        secret = settings.gitlab_webhook_secret.get_secret_value()
        if not x_gitlab_token or x_gitlab_token != secret:
            log.warning("Invalid webhook token")
            raise HTTPException(status_code=401, detail="Invalid webhook token")

    # Parse JSON payload
    try:
        payload = await request.json()
    except json.JSONDecodeError as e:
        log.error("Failed to parse webhook payload", error=str(e))
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from e

    # Only process merge request events
    if x_gitlab_event != "Merge Request Hook":
        log.debug("Ignoring non-MR event")
        return {"status": "ignored", "reason": "Not a merge request event"}

    # Parse webhook payload
    parser = GitLabWebhookParser()
    review_request = parser.parse(payload)

    if review_request is None:
        log.debug("Event does not require review")
        return {"status": "ignored", "reason": "Event does not trigger review"}

    log = log.bind(
        project_id=review_request.project_id,
        mr_iid=review_request.mr_iid,
        action=review_request.action,
    )

    log.info("Scheduling review for MR")

    # Schedule review in background
    # In production, this would be pushed to a task queue
    from ai_code_reviewer.review.orchestrator import schedule_review
    background_tasks.add_task(schedule_review, review_request)

    return {
        "status": "accepted",
        "message": "Review scheduled",
        "project_id": review_request.project_id,
        "mr_iid": review_request.mr_iid,
    }


@router.post("/github")
async def github_webhook(
    _request: Request,
    _background_tasks: BackgroundTasks,
    x_github_event: str | None = Header(default=None),
    _x_hub_signature_256: str | None = Header(default=None),
) -> dict[str, Any]:
    """Receive GitHub webhook events.

    Handles pull request events and schedules reviews.

    NOTE: GitHub integration is Phase 4. This is a placeholder.
    """
    logger.info("GitHub webhook received", event_type=x_github_event)

    # Phase 4: Implement GitHub webhook handling
    return {
        "status": "not_implemented",
        "message": "GitHub integration coming in Phase 4",
    }
