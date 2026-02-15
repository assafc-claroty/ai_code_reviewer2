"""Webhook receiver endpoints."""

import json
from typing import Any

import structlog
from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request

from ai_code_reviewer.api.dependencies import ConfigDep, ReviewSchedulerDep
from ai_code_reviewer.platforms.github.webhook import GitHubWebhookParser
from ai_code_reviewer.platforms.gitlab.webhook import GitLabWebhookParser

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/gitlab")
async def gitlab_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    settings: ConfigDep,
    scheduler: ReviewSchedulerDep,
    x_gitlab_token: str | None = Header(default=None),
    x_gitlab_event: str | None = Header(default=None),
) -> dict[str, Any]:
    """Receive GitLab webhook events.

    Handles merge request events and schedules reviews.

    Args:
        request: FastAPI request object
        background_tasks: FastAPI background tasks
        settings: Application settings (injected)
        scheduler: Review scheduler (injected)
        x_gitlab_token: GitLab webhook token header
        x_gitlab_event: GitLab event type header

    Returns:
        Response dictionary with status
    """
    log = logger.bind(event_type=x_gitlab_event)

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

    # Schedule review in background using injected scheduler
    background_tasks.add_task(scheduler.schedule, review_request)

    return {
        "status": "accepted",
        "message": "Review scheduled",
        "project_id": review_request.project_id,
        "mr_iid": review_request.mr_iid,
    }


@router.post("/github")
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    settings: ConfigDep,
    scheduler: ReviewSchedulerDep,
    x_github_event: str | None = Header(default=None),
    x_hub_signature_256: str | None = Header(default=None),
) -> dict[str, Any]:
    log = logger.bind(event_type=x_github_event)

    body = await request.body()

    parser = GitHubWebhookParser()

    if settings.github_webhook_secret:
        secret = settings.github_webhook_secret.get_secret_value()
        if not x_hub_signature_256:
            log.warning("Missing GitHub webhook signature")
            raise HTTPException(status_code=401, detail="Missing webhook signature")
        if not parser.verify_signature(body, x_hub_signature_256, secret):
            log.warning("Invalid GitHub webhook signature")
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        payload = json.loads(body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        log.error("Failed to parse webhook payload", error=str(e))
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from e

    if x_github_event != "pull_request":
        log.debug("Ignoring non-PR event")
        return {"status": "ignored", "reason": "Not a pull_request event"}

    review_request = parser.parse(payload)

    if review_request is None:
        log.debug("Event does not require review")
        return {"status": "ignored", "reason": "Event does not trigger review"}

    log = log.bind(
        project_id=review_request.project_id,
        mr_iid=review_request.mr_iid,
        action=review_request.action,
    )
    log.info("Scheduling review for PR")

    background_tasks.add_task(scheduler.schedule, review_request)

    return {
        "status": "accepted",
        "message": "Review scheduled",
        "project_id": review_request.project_id,
        "mr_iid": review_request.mr_iid,
    }
