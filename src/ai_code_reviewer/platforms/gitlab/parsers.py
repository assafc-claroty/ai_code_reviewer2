"""GitLab API response parsing.

Single responsibility: parse GitLab API JSON responses into domain models
with validation and error handling.
"""

from datetime import datetime
from typing import Any

from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError
from ai_code_reviewer.schemas.mr import (
    Author,
    DiffRefs,
    Discussion,
    MergeRequest,
    Note,
)


class GitLabResponseParser:
    """Parses GitLab API responses into domain models.

    Single responsibility: convert raw API JSON to validated Pydantic models.
    """

    def parse_merge_request(self, data: dict[str, Any]) -> MergeRequest:
        """Parse MR data from API response.

        Args:
            data: Raw JSON response from GitLab API

        Returns:
            Validated MergeRequest model

        Raises:
            GitLabAPIError: If required fields are missing or invalid
        """
        # Validate required fields to provide clear error messages
        required_fields = [
            "id",
            "iid",
            "project_id",
            "title",
            "state",
            "source_branch",
            "target_branch",
            "author",
            "created_at",
            "updated_at",
            "web_url",
            "sha",
        ]
        missing_fields = [f for f in required_fields if f not in data]
        if missing_fields:
            raise GitLabAPIError(
                f"Invalid MR response: missing fields {missing_fields}",
                response_body=str(data)[:500],
            )

        # Validate author structure
        author_data = data["author"]
        if not isinstance(author_data, dict):
            raise GitLabAPIError(
                "Invalid MR response: author is not a dict",
                response_body=str(author_data)[:500],
            )
        author_required = ["id", "username", "name"]
        missing_author = [f for f in author_required if f not in author_data]
        if missing_author:
            raise GitLabAPIError(
                f"Invalid MR response: author missing fields {missing_author}",
                response_body=str(author_data)[:500],
            )

        diff_refs = None
        diff_refs_data = data.get("diff_refs")
        if diff_refs_data and isinstance(diff_refs_data, dict):
            try:
                diff_refs = DiffRefs(
                    base_sha=diff_refs_data["base_sha"],
                    head_sha=diff_refs_data["head_sha"],
                    start_sha=diff_refs_data["start_sha"],
                )
            except KeyError as e:
                raise GitLabAPIError(
                    f"Invalid diff_refs structure: missing field {e}",
                    response_body=str(diff_refs_data)[:500],
                ) from e

        return MergeRequest(
            id=data["id"],
            iid=data["iid"],
            project_id=data["project_id"],
            title=data["title"],
            description=data.get("description"),
            state=data["state"],
            source_branch=data["source_branch"],
            target_branch=data["target_branch"],
            author=Author(
                id=author_data["id"],
                username=author_data["username"],
                name=author_data["name"],
                email=author_data.get("email"),
            ),
            created_at=self._parse_datetime(data["created_at"]),
            updated_at=self._parse_datetime(data["updated_at"]),
            web_url=data["web_url"],
            sha=data["sha"],
            diff_refs=diff_refs,
            labels=data.get("labels", []),
            draft=data.get("draft", False) or data.get("work_in_progress", False),
        )

    def parse_note(self, data: dict[str, Any]) -> Note:
        """Parse note data from API response.

        Args:
            data: Raw JSON response from GitLab API

        Returns:
            Validated Note model
        """
        return Note(
            id=data["id"],
            body=data["body"],
            author=Author(
                id=data["author"]["id"],
                username=data["author"]["username"],
                name=data["author"]["name"],
                email=data["author"].get("email"),
            ),
            created_at=self._parse_datetime(data["created_at"]),
            system=data.get("system", False),
            noteable_type=data.get("noteable_type", "MergeRequest"),
        )

    def parse_discussion(self, data: dict[str, Any]) -> Discussion:
        """Parse discussion data from API response.

        Args:
            data: Raw JSON response from GitLab API

        Returns:
            Validated Discussion model
        """
        return Discussion(
            id=data["id"],
            notes=[self.parse_note(n) for n in data.get("notes", [])],
        )

    def _parse_datetime(self, value: str) -> datetime:
        """Parse ISO datetime string from GitLab API.

        Args:
            value: ISO format datetime string

        Returns:
            Parsed datetime with timezone
        """
        return datetime.fromisoformat(value.replace("Z", "+00:00"))


def create_parser() -> GitLabResponseParser:
    """Create a GitLab response parser instance.

    Returns:
        Configured GitLabResponseParser
    """
    return GitLabResponseParser()
