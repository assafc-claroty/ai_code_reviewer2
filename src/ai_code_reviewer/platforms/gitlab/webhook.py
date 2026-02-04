"""GitLab webhook parsing and verification."""

import hmac
from typing import Any

import structlog

from ai_code_reviewer.platforms.base import WebhookParser
from ai_code_reviewer.schemas.mr import ReviewRequest

logger = structlog.get_logger(__name__)


# Actions that should trigger a review
REVIEWABLE_ACTIONS = {"open", "reopen", "update"}

# Actions that indicate MR is no longer active (explicit ignore)
TERMINAL_ACTIONS = {"close", "merge"}


class GitLabWebhookParser(WebhookParser):
    """Parser for GitLab webhook payloads."""

    def __init__(self, bot_username: str | None = None) -> None:
        """Initialize parser.

        Args:
            bot_username: Bot username to ignore (avoid reviewing own changes)
        """
        self._bot_username = bot_username
        self._logger = logger.bind(parser="gitlab")

    def can_handle(self, payload: dict[str, Any]) -> bool:
        """Check if this is a GitLab MR webhook."""
        return (
            payload.get("object_kind") == "merge_request"
            and "object_attributes" in payload
            and "project" in payload
        )

    def parse(self, payload: dict[str, Any]) -> ReviewRequest | None:
        """Parse GitLab webhook payload into review request.

        Returns None if the event should be ignored.
        """
        if not self.can_handle(payload):
            self._logger.debug("Cannot handle payload", object_kind=payload.get("object_kind"))
            return None

        attrs = payload.get("object_attributes")
        project = payload.get("project")

        if not isinstance(attrs, dict) or not isinstance(project, dict):
            self._logger.error(
                "Invalid payload structure",
                attrs_valid=isinstance(attrs, dict),
                project_valid=isinstance(project, dict),
            )
            return None

        action = attrs.get("action", "")

        # Check if this action should trigger a review
        if action not in REVIEWABLE_ACTIONS:
            log_msg = (
                "Ignoring MR event - MR is closed or merged"
                if action in TERMINAL_ACTIONS
                else "Ignoring non-reviewable action"
            )
            log_method = self._logger.info if action in TERMINAL_ACTIONS else self._logger.debug
            log_method(
                log_msg, action=action, mr_iid=attrs.get("iid"), project_id=project.get("id")
            )
            return None

        # Skip draft MRs
        if attrs.get("draft", False) or attrs.get("work_in_progress", False):
            self._logger.debug("Ignoring draft MR")
            return None

        # Get author username
        author_username = ""
        if "user" in payload:
            author_username = payload["user"].get("username", "")

        # Skip if author is the bot itself
        if self._bot_username and author_username == self._bot_username:
            self._logger.debug("Ignoring MR from bot itself")
            return None

        # Get commit SHA
        sha = ""
        if attrs.get("last_commit"):
            sha = attrs["last_commit"].get("id", "")

        if not sha:
            self._logger.warning("No commit SHA in webhook payload")
            return None

        try:
            project_path = project.get("path_with_namespace") or project.get("name") or "unknown"
            return ReviewRequest(
                platform="gitlab",
                project_id=project["id"],
                mr_iid=attrs["iid"],
                project_path=project_path,
                action=action,
                sha=sha,
                source_branch=attrs["source_branch"],
                target_branch=attrs["target_branch"],
                title=attrs["title"],
                author_username=author_username,
                force=False,
            )
        except KeyError as e:
            self._logger.error(
                "Invalid payload: missing required field",
                field=str(e),
            )
            return None

    def verify_signature(
        self,
        _payload: bytes,
        signature: str,
        secret: str,
    ) -> bool:
        """Verify GitLab webhook signature.

        GitLab sends the secret token directly in X-Gitlab-Token header,
        not as a signature. This method checks if they match.

        Args:
            payload: Raw request body (unused for GitLab)
            signature: Value from X-Gitlab-Token header
            secret: Configured webhook secret

        Returns:
            True if signature matches secret
        """
        # GitLab just sends the token directly, not a signature
        return hmac.compare_digest(signature, secret)


def create_webhook_parser(bot_username: str | None = None) -> GitLabWebhookParser:
    """Create a GitLab webhook parser.

    Args:
        bot_username: Optional bot username to ignore

    Returns:
        Configured webhook parser
    """
    return GitLabWebhookParser(bot_username=bot_username)
