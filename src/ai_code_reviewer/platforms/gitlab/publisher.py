"""GitLab comment publisher with deduplication."""

import hashlib
import re

import structlog

from ai_code_reviewer.platforms.base import CommentPublisher
from ai_code_reviewer.platforms.gitlab.client import GitLabClient
from ai_code_reviewer.schemas.mr import DiffPosition
from ai_code_reviewer.schemas.review import InlineComment

logger = structlog.get_logger(__name__)

# Marker to identify bot comments
BOT_MARKER = "<!-- ai-code-reviewer -->"


class GitLabPublisher(CommentPublisher):
    """Publishes review comments to GitLab with deduplication."""

    def __init__(
        self,
        client: GitLabClient,
        bot_username: str = "ai-code-reviewer",
    ) -> None:
        """Initialize publisher.

        Args:
            client: GitLab API client
            bot_username: Username to identify bot comments
        """
        self._client = client
        self._bot_username = bot_username
        self._logger = logger.bind(publisher="gitlab")

    async def publish_summary(
        self,
        project_id: int,
        mr_iid: int,
        summary: str,
    ) -> None:
        """Publish summary comment to MR."""
        # Add bot marker for identification
        body = f"{BOT_MARKER}\n\n{summary}"

        self._logger.info(
            "Publishing summary comment",
            project_id=project_id,
            mr_iid=mr_iid,
        )

        await self._client.create_mr_note(
            project_id=project_id,
            mr_iid=mr_iid,
            body=body,
        )

    async def publish_inline_comments(
        self,
        project_id: int,
        mr_iid: int,
        comments: list[InlineComment],
        diff_refs: dict[str, str],
    ) -> int:
        """Publish inline comments with deduplication.

        Returns number of comments actually published.
        """
        if not comments:
            return 0

        # Get existing comment signatures for deduplication
        existing_signatures = await self.get_existing_comment_signatures(
            project_id=project_id,
            mr_iid=mr_iid,
        )

        published_count = 0

        for comment in comments:
            # Generate signature for this comment
            signature = self._generate_comment_signature(comment)

            # Skip if already posted
            if signature in existing_signatures:
                self._logger.debug(
                    "Skipping duplicate comment",
                    file=comment.file_path,
                    line=comment.line,
                )
                continue

            # Build position for inline comment
            position = DiffPosition(
                base_sha=diff_refs["base_sha"],
                start_sha=diff_refs["start_sha"],
                head_sha=diff_refs["head_sha"],
                old_path=comment.file_path,
                new_path=comment.file_path,
                position_type="text",
                new_line=comment.line,
                old_line=None,
            )

            # Add signature to body for future deduplication
            body = f"{BOT_MARKER}\n<!-- sig:{signature} -->\n\n{comment.body}"

            try:
                await self._client.create_mr_discussion(
                    project_id=project_id,
                    mr_iid=mr_iid,
                    body=body,
                    position=position,
                )
                published_count += 1
                self._logger.debug(
                    "Published inline comment",
                    file=comment.file_path,
                    line=comment.line,
                )
            except Exception as e:
                # Log but don't fail the whole operation
                self._logger.warning(
                    "Failed to publish inline comment",
                    file=comment.file_path,
                    line=comment.line,
                    error=str(e),
                )

        self._logger.info(
            "Published inline comments",
            total=len(comments),
            published=published_count,
            skipped=len(comments) - published_count,
        )

        return published_count

    async def get_existing_comment_signatures(
        self,
        project_id: int,
        mr_iid: int,
    ) -> set[str]:
        """Get signatures of existing bot comments."""
        signatures: set[str] = set()

        try:
            discussions = await self._client.list_mr_discussions(
                project_id=project_id,
                mr_iid=mr_iid,
            )

            for discussion in discussions:
                for note in discussion.notes:
                    # Check if this is a bot comment
                    if BOT_MARKER not in note.body:
                        continue

                    # Extract signature if present
                    signature = self._extract_signature(note.body)
                    if signature:
                        signatures.add(signature)

        except Exception as e:
            self._logger.warning(
                "Failed to get existing comments",
                error=str(e),
            )

        return signatures

    def _generate_comment_signature(self, comment: InlineComment) -> str:
        """Generate a unique signature for a comment."""
        # Signature based on file, line, and finding ID
        # Using SHA256 for better collision resistance (truncated to 12 chars)
        content = f"{comment.file_path}:{comment.line}:{comment.finding_id}"
        return hashlib.sha256(content.encode()).hexdigest()[:12]

    def _extract_signature(self, body: str) -> str | None:
        """Extract signature from comment body."""
        match = re.search(r"<!-- sig:([a-f0-9]+) -->", body)
        return match.group(1) if match else None


def create_publisher(client: GitLabClient, bot_username: str = "ai-code-reviewer") -> GitLabPublisher:
    """Create a GitLab comment publisher.

    Args:
        client: GitLab API client
        bot_username: Bot username for identification

    Returns:
        Configured publisher
    """
    return GitLabPublisher(client=client, bot_username=bot_username)
