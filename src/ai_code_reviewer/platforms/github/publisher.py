"""GitHub comment publisher with deduplication."""

import structlog

from ai_code_reviewer.platforms.base import CommentPublisher
from ai_code_reviewer.platforms.constants import BOT_MARKER
from ai_code_reviewer.platforms.github.comment_client import GitHubCommentClient
from ai_code_reviewer.schemas.mr import MRChanges
from ai_code_reviewer.schemas.review import InlineComment
from ai_code_reviewer.utils.diff import FileDiffMapping, LineType

logger = structlog.get_logger(__name__)


class GitHubPublisher(CommentPublisher):
    """Publishes review comments to GitHub with deduplication."""

    def __init__(
        self,
        comment_client: GitHubCommentClient,
        bot_username: str = "ai-code-reviewer",
    ) -> None:
        self._client = comment_client
        self._bot_username = bot_username
        self._logger = logger.bind(publisher="github")

    async def publish_summary(
        self,
        project_id: int,
        mr_iid: int,
        summary: str,
    ) -> None:
        body = f"{BOT_MARKER}\n\n{summary}"
        self._logger.info("Publishing summary comment", project_id=project_id, mr_iid=mr_iid)
        await self._client.create_issue_comment(pr_number=mr_iid, body=body)

    async def publish_inline_comments(
        self,
        project_id: int,
        mr_iid: int,
        comments: list[InlineComment],
        diff_refs: dict[str, str],
        mr_changes: MRChanges | None = None,
    ) -> int:
        if not comments:
            return 0

        diff_mappings = self.build_diff_mappings(mr_changes) if mr_changes else {}
        existing_signatures = await self.get_existing_comment_signatures(project_id, mr_iid)
        published_count = 0
        head_sha = diff_refs.get("head_sha", "")

        for comment in comments:
            if await self._try_publish_comment(
                comment, head_sha, existing_signatures, mr_iid, diff_mappings
            ):
                published_count += 1

        self._logger.info(
            "Published inline comments",
            total=len(comments),
            published=published_count,
            skipped=len(comments) - published_count,
        )
        return published_count

    async def _try_publish_comment(
        self,
        comment: InlineComment,
        head_sha: str,
        existing_signatures: set[str],
        pr_number: int,
        diff_mappings: dict[str, FileDiffMapping],
    ) -> bool:
        signature = self.generate_comment_signature(comment)

        if signature in existing_signatures:
            self._logger.debug(
                "Skipping duplicate comment", file=comment.file_path, line=comment.line
            )
            return False

        line = self._resolve_line(comment, diff_mappings)
        if line is None:
            self._logger.debug(
                "Skipping comment on line not in diff",
                file=comment.file_path,
                line=comment.line,
            )
            return False

        body = self.build_comment_body(comment, signature, BOT_MARKER)

        try:
            await self._client.create_review_comment(
                pr_number=pr_number,
                body=body,
                commit_id=head_sha,
                path=comment.file_path,
                line=line,
                side="RIGHT",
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
                error_type=type(e).__name__,
            )
            return False

    def _resolve_line(
        self,
        comment: InlineComment,
        diff_mappings: dict[str, FileDiffMapping],
    ) -> int | None:
        file_mapping = diff_mappings.get(comment.file_path)
        if not file_mapping:
            return comment.line
        line_info = file_mapping.get_position(comment.line)
        if line_info is None:
            return None
        if line_info.line_type in (LineType.ADDED, LineType.CONTEXT):
            return line_info.new_line or comment.line
        return None

    async def get_existing_comment_signatures(
        self,
        project_id: int,  # noqa: ARG002
        mr_iid: int,
    ) -> set[str]:
        signatures: set[str] = set()
        try:
            for note in await self._client.list_issue_comments(mr_iid):
                if BOT_MARKER in note.body:
                    sig = self.extract_signature(note.body)
                    if sig:
                        signatures.add(sig)
            for discussion in await self._client.list_review_comments(mr_iid):
                for note in discussion.notes:
                    if BOT_MARKER in note.body:
                        sig = self.extract_signature(note.body)
                        if sig:
                            signatures.add(sig)
        except Exception as e:
            self._logger.warning(
                "Failed to get existing comments", error=str(e), error_type=type(e).__name__
            )
        return signatures


def create_publisher(
    comment_client: GitHubCommentClient, bot_username: str = "ai-code-reviewer"
) -> GitHubPublisher:
    return GitHubPublisher(comment_client=comment_client, bot_username=bot_username)
