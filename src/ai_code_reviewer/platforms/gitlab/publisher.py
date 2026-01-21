"""GitLab comment publisher with deduplication."""

import hashlib
import re

import structlog

from ai_code_reviewer.platforms.base import CommentPublisher
from ai_code_reviewer.platforms.gitlab.client import GitLabClient
from ai_code_reviewer.schemas.mr import DiffPosition, MRChanges
from ai_code_reviewer.schemas.review import InlineComment
from ai_code_reviewer.utils.diff import FileDiffMapping, LineType, parse_diff_mapping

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
        body = f"{BOT_MARKER}\n\n{summary}"
        self._logger.info("Publishing summary comment", project_id=project_id, mr_iid=mr_iid)
        await self._client.create_mr_note(project_id=project_id, mr_iid=mr_iid, body=body)

    async def publish_inline_comments(
        self,
        project_id: int,
        mr_iid: int,
        comments: list[InlineComment],
        diff_refs: dict[str, str],
        mr_changes: MRChanges | None = None,
    ) -> int:
        """Publish inline comments with deduplication."""
        if not comments:
            return 0

        diff_mappings = self._build_diff_mappings(mr_changes) if mr_changes else {}
        existing_signatures = await self.get_existing_comment_signatures(project_id, mr_iid)
        published_count = 0

        for comment in comments:
            if await self._try_publish_comment(
                comment, diff_refs, existing_signatures, project_id, mr_iid, diff_mappings
            ):
                published_count += 1

        self._log_publish_summary(len(comments), published_count)
        return published_count

    def _build_diff_mappings(self, mr_changes: MRChanges) -> dict[str, FileDiffMapping]:
        mappings: dict[str, FileDiffMapping] = {}
        for change in mr_changes.changes:
            mapping = parse_diff_mapping(change.diff, change.new_path)
            mappings[change.new_path] = mapping
            if change.old_path != change.new_path:
                mappings[change.old_path] = mapping
        return mappings

    async def _try_publish_comment(
        self,
        comment: InlineComment,
        diff_refs: dict[str, str],
        existing_signatures: set[str],
        project_id: int,
        mr_iid: int,
        diff_mappings: dict[str, FileDiffMapping],
    ) -> bool:
        """Try to publish a single comment. Returns True if published."""
        signature = self._generate_comment_signature(comment)

        if signature in existing_signatures:
            self._logger.debug(
                "Skipping duplicate comment", file=comment.file_path, line=comment.line
            )
            return False

        position = self._build_position(comment, diff_refs, diff_mappings)
        if position is None:
            self._logger.debug(
                "Skipping comment on line not in diff",
                file=comment.file_path,
                line=comment.line,
            )
            return False

        body = self._build_comment_body(comment, signature)

        try:
            await self._client.create_mr_discussion(
                project_id=project_id, mr_iid=mr_iid, body=body, position=position
            )
            self._logger.debug(
                "Published inline comment", file=comment.file_path, line=comment.line
            )
            return True
        except Exception as e:
            self._logger.warning(
                "Failed to publish inline comment",
                file=comment.file_path,
                line=comment.line,
                error=str(e),
            )
            return False

    def _build_position(
        self,
        comment: InlineComment,
        diff_refs: dict[str, str],
        diff_mappings: dict[str, FileDiffMapping],
    ) -> DiffPosition | None:
        """Build diff position for inline comment.

        Returns None if the line is not in the diff (cannot comment on it).
        """
        file_mapping = diff_mappings.get(comment.file_path)

        old_line: int | None = None
        new_line: int | None = comment.line

        if file_mapping:
            line_info = file_mapping.get_position(comment.line)
            if line_info is None:
                return None

            if line_info.line_type == LineType.ADDED:
                old_line = None
                new_line = line_info.new_line
            elif line_info.line_type == LineType.CONTEXT:
                old_line = line_info.old_line
                new_line = line_info.new_line

        return DiffPosition(
            base_sha=diff_refs["base_sha"],
            start_sha=diff_refs["start_sha"],
            head_sha=diff_refs["head_sha"],
            old_path=comment.file_path,
            new_path=comment.file_path,
            position_type="text",
            new_line=new_line,
            old_line=old_line,
        )

    def _build_comment_body(self, comment: InlineComment, signature: str) -> str:
        """Build comment body with bot marker and signature."""
        return f"{BOT_MARKER}\n<!-- sig:{signature} -->\n\n{comment.body}"

    def _log_publish_summary(self, total: int, published: int) -> None:
        """Log summary of publish operation."""
        self._logger.info(
            "Published inline comments", total=total, published=published, skipped=total - published
        )

    async def get_existing_comment_signatures(self, project_id: int, mr_iid: int) -> set[str]:
        """Get signatures of existing bot comments."""
        signatures: set[str] = set()

        try:
            discussions = await self._client.list_mr_discussions(
                project_id=project_id, mr_iid=mr_iid
            )
            for discussion in discussions:
                for note in discussion.notes:
                    if BOT_MARKER in note.body:
                        signature = self._extract_signature(note.body)
                        if signature:
                            signatures.add(signature)
        except Exception as e:
            self._logger.warning("Failed to get existing comments", error=str(e))

        return signatures

    def _generate_comment_signature(self, comment: InlineComment) -> str:
        """Generate a unique signature for a comment."""
        content = f"{comment.file_path}:{comment.line}:{comment.finding_id}"
        return hashlib.sha256(content.encode()).hexdigest()[:12]

    def _extract_signature(self, body: str) -> str | None:
        """Extract signature from comment body."""
        match = re.search(r"<!-- sig:([a-f0-9]+) -->", body)
        return match.group(1) if match else None


def create_publisher(
    client: GitLabClient, bot_username: str = "ai-code-reviewer"
) -> GitLabPublisher:
    """Create a GitLab comment publisher."""
    return GitLabPublisher(client=client, bot_username=bot_username)
