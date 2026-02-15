"""Base protocol definitions for platform integrations.

These protocols define the contracts for platform-specific implementations,
following the Open/Closed Principle by allowing new platforms to be added
without modifying existing code.
"""

import hashlib
import re
from abc import ABC, abstractmethod
from typing import Any, Protocol

from ai_code_reviewer.schemas.mr import (
    DiffPosition,
    Discussion,
    MergeRequest,
    MRChanges,
    Note,
    ReviewRequest,
)
from ai_code_reviewer.schemas.review import InlineComment
from ai_code_reviewer.utils.diff import FileDiffMapping, parse_diff_mapping


class PlatformClient(Protocol):
    """Protocol for platform API clients.

    Defines the contract that all platform clients must implement.
    This allows the application to work with any platform (GitLab, GitHub, etc.)
    without being coupled to specific implementations.
    """

    async def get_merge_request(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MergeRequest:
        """Get merge request details."""
        ...

    async def get_merge_request_changes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MRChanges:
        """Get merge request changes (diff)."""
        ...

    async def get_file_content(
        self,
        project_id: int,
        file_path: str,
        ref: str,
    ) -> str:
        """Get file content at specific ref."""
        ...

    async def create_note(
        self,
        project_id: int,
        mr_iid: int,
        body: str,
    ) -> Note:
        """Create a note/comment on the MR."""
        ...

    async def create_inline_comment(
        self,
        project_id: int,
        mr_iid: int,
        body: str,
        position: DiffPosition,
    ) -> Discussion:
        """Create an inline comment on a specific line."""
        ...

    async def list_discussions(
        self,
        project_id: int,
        mr_iid: int,
    ) -> list[Discussion]:
        """List all discussions on the MR."""
        ...

    async def close(self) -> None:
        """Clean up resources."""
        ...


class WebhookParser(ABC):
    """Abstract webhook payload parser.

    Each platform must implement this to parse incoming webhook payloads
    into a common ReviewRequest format.
    """

    @abstractmethod
    def can_handle(self, payload: dict[str, Any]) -> bool:
        """Check if this parser can handle the payload."""

    @abstractmethod
    def parse(self, payload: dict[str, Any]) -> ReviewRequest | None:
        """Parse webhook payload into a review request.

        Returns None if the event should be ignored.
        """

    @abstractmethod
    def verify_signature(
        self,
        payload: bytes,
        signature: str,
        secret: str,
    ) -> bool:
        """Verify webhook signature."""


class CommentPublisher(ABC):
    """Abstract comment publisher.

    Handles publishing review comments to the platform with proper
    deduplication and formatting.
    """

    @abstractmethod
    async def publish_summary(
        self,
        project_id: int,
        mr_iid: int,
        summary: str,
    ) -> None:
        """Publish summary comment to MR."""

    @abstractmethod
    async def publish_inline_comments(
        self,
        project_id: int,
        mr_iid: int,
        comments: list[InlineComment],
        diff_refs: dict[str, str],
        mr_changes: MRChanges | None = None,
    ) -> int:
        """Publish inline comments.

        Args:
            project_id: Project identifier
            mr_iid: Merge request internal ID
            comments: List of inline comments to publish
            diff_refs: Dictionary with base_sha, start_sha, head_sha
            mr_changes: Optional MR changes for accurate diff positioning

        Returns:
            Number of comments published (may be less due to deduplication).
        """

    @abstractmethod
    async def get_existing_comment_signatures(
        self,
        project_id: int,
        mr_iid: int,
    ) -> set[str]:
        """Get signatures of existing bot comments for deduplication."""

    # --- Shared concrete helpers for all publisher implementations ---

    _SIGNATURE_PATTERN = re.compile(r"<!-- sig:([a-f0-9]+) -->")

    def build_diff_mappings(self, mr_changes: MRChanges) -> dict[str, FileDiffMapping]:
        mappings: dict[str, FileDiffMapping] = {}
        for change in mr_changes.changes:
            mapping = parse_diff_mapping(change.diff, change.new_path)
            mappings[change.new_path] = mapping
            if change.old_path != change.new_path:
                mappings[change.old_path] = mapping
        return mappings

    def generate_comment_signature(self, comment: InlineComment) -> str:
        content = f"{comment.file_path}:{comment.line}:{comment.finding_id}"
        return hashlib.sha256(content.encode()).hexdigest()[:12]

    def extract_signature(self, body: str) -> str | None:
        match = self._SIGNATURE_PATTERN.search(body)
        return match.group(1) if match else None

    def build_comment_body(self, comment: InlineComment, signature: str, bot_marker: str) -> str:
        return f"{bot_marker}\n<!-- sig:{signature} -->\n\n{comment.body}"


class ContextFetcher(Protocol):
    """Protocol for fetching context from platforms.

    Used by ContextBuilder and ReviewOrchestrator to get MR/PR details
    and file contents from the platform.
    """

    async def get_merge_request(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MergeRequest:
        """Get merge request details."""

    async def get_merge_request_changes(
        self,
        project_id: int,
        mr_iid: int,
    ) -> MRChanges:
        """Get merge request changes (diff)."""

    async def get_file_content(
        self,
        project_id: int,
        file_path: str,
        ref: str,
    ) -> str:
        """Get file content at specific ref."""

    async def get_repository_tree(
        self,
        project_id: int,
        ref: str,
        path: str = "",
        recursive: bool = False,
    ) -> list[dict[str, Any]]:
        """Get repository tree (file listing)."""
