"""GitHub API response parsing."""

from typing import Any

from ai_code_reviewer.platforms.common_parsers import (
    parse_author_from_dict,
    parse_iso_datetime,
    validate_required_fields,
)
from ai_code_reviewer.platforms.github.exceptions import GitHubAPIError
from ai_code_reviewer.schemas.mr import (
    DiffRefs,
    Discussion,
    MergeRequest,
    Note,
)


class GitHubResponseParser:
    """Parses GitHub API responses into domain models."""

    def parse_pull_request(self, data: dict[str, Any], project_id: int) -> MergeRequest:
        required = [
            "id",
            "number",
            "title",
            "state",
            "user",
            "base",
            "head",
            "created_at",
            "updated_at",
            "html_url",
        ]
        missing = validate_required_fields(data, required)
        if missing:
            raise GitHubAPIError(
                f"Invalid PR response: missing fields {missing}",
                response_body=str(data)[:500],
            )
        user = data["user"]
        if not isinstance(user, dict):
            raise GitHubAPIError(
                "Invalid PR response: user is not a dict",
                response_body=str(user)[:500],
            )
        base = data["base"]
        head = data["head"]
        base_sha = base.get("sha", "") if isinstance(base, dict) else ""
        head_sha = head.get("sha", "") if isinstance(head, dict) else ""
        diff_refs = DiffRefs(
            base_sha=base_sha,
            head_sha=head_sha,
            start_sha=base_sha,
        )
        labels = [lb.get("name", "") for lb in data.get("labels", []) if isinstance(lb, dict)]
        return MergeRequest(
            id=data["id"],
            iid=data["number"],
            project_id=project_id,
            title=data["title"],
            description=data.get("body"),
            state=data["state"],
            source_branch=head.get("ref", "") if isinstance(head, dict) else "",
            target_branch=base.get("ref", "") if isinstance(base, dict) else "",
            author=parse_author_from_dict(user, username_field="login"),
            created_at=parse_iso_datetime(data["created_at"]),
            updated_at=parse_iso_datetime(data["updated_at"]),
            web_url=data["html_url"],
            sha=head_sha,
            diff_refs=diff_refs,
            labels=labels,
            draft=data.get("draft", False),
        )

    def parse_comment(self, data: dict[str, Any]) -> Note:
        required = ["id", "body", "user", "created_at"]
        missing = validate_required_fields(data, required)
        if missing:
            raise GitHubAPIError(
                f"Invalid comment response: missing fields {missing}",
                response_body=str(data)[:500],
            )
        user = data["user"]
        if not isinstance(user, dict):
            raise GitHubAPIError(
                "Invalid comment response: user is not a dict",
                response_body=str(user)[:500],
            )
        return Note(
            id=data["id"],
            body=data["body"],
            author=parse_author_from_dict(user, username_field="login"),
            created_at=parse_iso_datetime(data["created_at"]),
            system=False,
            noteable_type="MergeRequest",
        )

    def parse_review_thread(self, data: dict[str, Any]) -> Discussion:
        note = self.parse_comment(data)
        return Discussion(id=str(data["id"]), notes=[note])


def create_parser() -> GitHubResponseParser:
    return GitHubResponseParser()
