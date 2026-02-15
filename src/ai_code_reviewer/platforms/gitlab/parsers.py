"""GitLab API response parsing.

Single responsibility: parse GitLab API JSON responses into domain models
with validation and error handling.
"""

from typing import Any

from ai_code_reviewer.platforms.common_parsers import (
    parse_author_from_dict,
    parse_iso_datetime,
    validate_required_fields,
)
from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError
from ai_code_reviewer.schemas.mr import (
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
        missing_fields = validate_required_fields(data, required_fields)
        if missing_fields:
            raise GitLabAPIError(
                f"Invalid MR response: missing fields {missing_fields}",
                response_body=str(data)[:500],
            )

        author_data = data["author"]
        if not isinstance(author_data, dict):
            raise GitLabAPIError(
                "Invalid MR response: author is not a dict",
                response_body=str(author_data)[:500],
            )

        diff_refs = self._parse_diff_refs(data.get("diff_refs"))

        return MergeRequest(
            id=data["id"],
            iid=data["iid"],
            project_id=data["project_id"],
            title=data["title"],
            description=data.get("description"),
            state=data["state"],
            source_branch=data["source_branch"],
            target_branch=data["target_branch"],
            author=parse_author_from_dict(author_data, username_field="username"),
            created_at=parse_iso_datetime(data["created_at"]),
            updated_at=parse_iso_datetime(data["updated_at"]),
            web_url=data["web_url"],
            sha=data["sha"],
            diff_refs=diff_refs,
            labels=data.get("labels", []),
            draft=data.get("draft", False) or data.get("work_in_progress", False),
        )

    def _parse_diff_refs(self, diff_refs_data: Any) -> DiffRefs | None:
        """Parse diff_refs structure from API response.

        Args:
            diff_refs_data: Diff refs data from API

        Returns:
            DiffRefs model or None if not present

        Raises:
            GitLabAPIError: If diff_refs structure is invalid
        """
        if not diff_refs_data or not isinstance(diff_refs_data, dict):
            return None

        try:
            return DiffRefs(
                base_sha=diff_refs_data["base_sha"],
                head_sha=diff_refs_data["head_sha"],
                start_sha=diff_refs_data["start_sha"],
            )
        except KeyError as e:
            raise GitLabAPIError(
                f"Invalid diff_refs structure: missing field {e}",
                response_body=str(diff_refs_data)[:500],
            ) from e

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
            author=parse_author_from_dict(data["author"], username_field="username"),
            created_at=parse_iso_datetime(data["created_at"]),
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


def create_parser() -> GitLabResponseParser:
    """Create a GitLab response parser instance.

    Returns:
        Configured GitLabResponseParser
    """
    return GitLabResponseParser()
