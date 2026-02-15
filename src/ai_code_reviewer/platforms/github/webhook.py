"""GitHub webhook parsing and verification."""

import hashlib
import hmac
from typing import Any

import structlog

from ai_code_reviewer.platforms.base import WebhookParser
from ai_code_reviewer.schemas.mr import ReviewRequest

logger = structlog.get_logger(__name__)

REVIEWABLE_ACTIONS = {"opened", "synchronize", "reopened"}
TERMINAL_ACTIONS = {"closed"}


class GitHubWebhookParser(WebhookParser):
    """Parser for GitHub pull_request webhook payloads."""

    def __init__(self, bot_username: str | None = None) -> None:
        self._bot_username = bot_username
        self._logger = logger.bind(parser="github")

    def can_handle(self, payload: dict[str, Any]) -> bool:
        return "pull_request" in payload and isinstance(payload.get("action"), str)

    def parse(self, payload: dict[str, Any]) -> ReviewRequest | None:
        if not self.can_handle(payload):
            self._logger.debug("Cannot handle payload", action=payload.get("action"))
            return None

        pr = payload.get("pull_request")
        repo = payload.get("repository")

        if not isinstance(pr, dict) or not isinstance(repo, dict):
            self._logger.error(
                "Invalid payload structure",
                pr_valid=isinstance(pr, dict),
                repo_valid=isinstance(repo, dict),
            )
            return None

        action = payload.get("action", "")

        if action not in REVIEWABLE_ACTIONS:
            log_msg = (
                "Ignoring PR event - PR is closed"
                if action in TERMINAL_ACTIONS
                else "Ignoring non-reviewable action"
            )
            log_method = self._logger.info if action in TERMINAL_ACTIONS else self._logger.debug
            log_method(
                log_msg,
                action=action,
                mr_iid=pr.get("number"),
                project_id=repo.get("id"),
            )
            return None

        if pr.get("draft", False):
            self._logger.debug("Ignoring draft PR")
            return None

        author_username = ""
        user = pr.get("user")
        if isinstance(user, dict):
            author_username = user.get("login", "")

        if self._bot_username and author_username == self._bot_username:
            self._logger.debug("Ignoring PR from bot itself")
            return None

        head = pr.get("head")
        base = pr.get("base")
        sha = head.get("sha", "") if isinstance(head, dict) else ""
        source_branch = head.get("ref", "") if isinstance(head, dict) else ""
        target_branch = base.get("ref", "") if isinstance(base, dict) else ""

        if not sha:
            self._logger.warning("No commit SHA in webhook payload")
            return None

        project_path = str(repo.get("full_name") or repo.get("name") or "unknown")
        project_id = int(repo.get("id", 0))

        try:
            return ReviewRequest(
                platform="github",
                project_id=project_id,
                mr_iid=pr["number"],
                project_path=project_path,
                action=action,
                sha=sha,
                source_branch=source_branch,
                target_branch=target_branch,
                title=pr.get("title", ""),
                author_username=author_username,
                force=False,
            )
        except KeyError as e:
            self._logger.error("Invalid payload: missing required field", field=str(e))
            return None

    def verify_signature(
        self,
        payload: bytes,
        signature: str,
        secret: str,
    ) -> bool:
        if not signature.startswith("sha256="):
            return False
        expected = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        received = signature[7:].strip().lower()
        return hmac.compare_digest(expected, received)


def create_webhook_parser(bot_username: str | None = None) -> GitHubWebhookParser:
    return GitHubWebhookParser(bot_username=bot_username)
