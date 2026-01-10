"""Comment deduplication logic."""

import hashlib

import structlog

from ai_code_reviewer.schemas.review import FileFinding, InlineComment

logger = structlog.get_logger(__name__)


class CommentDeduplicator:
    """Deduplicates review comments to avoid spam."""

    def __init__(self) -> None:
        """Initialize deduplicator."""
        self._logger = logger.bind(component="CommentDeduplicator")

    def deduplicate_findings(
        self,
        findings: list[FileFinding],
    ) -> list[FileFinding]:
        """Remove duplicate findings.

        Duplicates are identified by file path, line range, and category.

        Args:
            findings: List of findings to deduplicate

        Returns:
            Deduplicated list of findings
        """
        seen: set[str] = set()
        unique: list[FileFinding] = []

        for finding in findings:
            # Create signature for deduplication
            signature = self._finding_signature(finding)

            if signature in seen:
                self._logger.debug(
                    "Skipping duplicate finding",
                    file=finding.file_path,
                    line=finding.line_start,
                )
                continue

            seen.add(signature)
            unique.append(finding)

        if len(findings) != len(unique):
            self._logger.info(
                "Deduplicated findings",
                original=len(findings),
                unique=len(unique),
            )

        return unique

    def deduplicate_comments(
        self,
        comments: list[InlineComment],
        existing_signatures: set[str],
    ) -> list[InlineComment]:
        """Remove comments that already exist.

        Args:
            comments: Comments to post
            existing_signatures: Signatures of existing comments

        Returns:
            Comments that don't already exist
        """
        new_comments: list[InlineComment] = []

        for comment in comments:
            signature = self._comment_signature(comment)

            if signature in existing_signatures:
                self._logger.debug(
                    "Skipping existing comment",
                    file=comment.file_path,
                    line=comment.line,
                )
                continue

            new_comments.append(comment)

        if len(comments) != len(new_comments):
            self._logger.info(
                "Filtered existing comments",
                original=len(comments),
                new=len(new_comments),
            )

        return new_comments

    def _finding_signature(self, finding: FileFinding) -> str:
        """Generate signature for a finding."""
        content = (
            f"{finding.file_path}:{finding.line_start}:{finding.line_end}:{finding.category.value}"
        )
        return hashlib.md5(content.encode(), usedforsecurity=False).hexdigest()

    def _comment_signature(self, comment: InlineComment) -> str:
        """Generate signature for a comment."""
        content = f"{comment.file_path}:{comment.line}:{comment.finding_id}"
        return hashlib.md5(content.encode(), usedforsecurity=False).hexdigest()[:12]


def create_deduplicator() -> CommentDeduplicator:
    """Create a comment deduplicator."""
    return CommentDeduplicator()
