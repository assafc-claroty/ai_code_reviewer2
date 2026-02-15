"""Common parsing utilities shared across platforms."""

from datetime import datetime
from typing import Any

from ai_code_reviewer.schemas.mr import Author


def parse_iso_datetime(value: str) -> datetime:
    """Parse ISO datetime string with Z suffix.

    Args:
        value: ISO format datetime string (e.g., "2024-01-01T12:00:00Z")

    Returns:
        Parsed datetime with timezone
    """
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def parse_author_from_dict(data: dict[str, Any], username_field: str = "username") -> Author:
    """Parse Author from API response dict.

    Args:
        data: Author data dict with id, username/login, name, email fields
        username_field: Name of the username field ("username" for GitLab, "login" for GitHub)

    Returns:
        Validated Author model
    """
    username = data.get(username_field, "")
    return Author(
        id=data.get("id", 0),
        username=username,
        name=data.get("name") or username,
        email=data.get("email"),
    )


def validate_required_fields(
    data: dict[str, Any],
    required_fields: list[str],
) -> list[str]:
    """Validate that required fields are present in data.

    Args:
        data: Data dict to validate
        required_fields: List of required field names

    Returns:
        List of missing field names (empty if all present)
    """
    return [f for f in required_fields if f not in data]
