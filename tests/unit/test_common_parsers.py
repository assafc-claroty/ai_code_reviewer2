"""Tests for common parsing utilities."""

from datetime import UTC, datetime

from ai_code_reviewer.platforms.common_parsers import (
    parse_author_from_dict,
    parse_iso_datetime,
    validate_required_fields,
)
from ai_code_reviewer.schemas.mr import Author


class TestParseIsoDatetime:
    def test_parse_with_z_suffix(self) -> None:
        result = parse_iso_datetime("2024-01-15T12:30:45Z")
        expected = datetime(2024, 1, 15, 12, 30, 45, tzinfo=UTC)
        assert result == expected

    def test_parse_with_timezone(self) -> None:
        result = parse_iso_datetime("2024-01-15T12:30:45+00:00")
        expected = datetime(2024, 1, 15, 12, 30, 45, tzinfo=UTC)
        assert result == expected

    def test_parse_with_different_timezone(self) -> None:
        result = parse_iso_datetime("2024-01-15T12:30:45+05:30")
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15


class TestParseAuthorFromDict:
    def test_parse_with_username_field(self) -> None:
        data = {
            "id": 123,
            "username": "testuser",
            "name": "Test User",
            "email": "test@example.com",
        }
        result = parse_author_from_dict(data, username_field="username")
        assert result == Author(
            id=123,
            username="testuser",
            name="Test User",
            email="test@example.com",
        )

    def test_parse_with_login_field(self) -> None:
        data = {
            "id": 456,
            "login": "githubuser",
            "name": "GitHub User",
            "email": "github@example.com",
        }
        result = parse_author_from_dict(data, username_field="login")
        assert result == Author(
            id=456,
            username="githubuser",
            name="GitHub User",
            email="github@example.com",
        )

    def test_parse_with_missing_name_uses_username(self) -> None:
        data = {
            "id": 789,
            "username": "noname",
        }
        result = parse_author_from_dict(data, username_field="username")
        assert result.username == "noname"
        assert result.name == "noname"

    def test_parse_with_missing_id_defaults_to_zero(self) -> None:
        data = {
            "username": "testuser",
            "name": "Test",
        }
        result = parse_author_from_dict(data, username_field="username")
        assert result.id == 0

    def test_parse_with_missing_email_is_none(self) -> None:
        data = {
            "id": 123,
            "username": "testuser",
            "name": "Test",
        }
        result = parse_author_from_dict(data, username_field="username")
        assert result.email is None


class TestValidateRequiredFields:
    def test_all_fields_present_returns_empty_list(self) -> None:
        data = {"id": 1, "name": "test", "status": "active"}
        result = validate_required_fields(data, ["id", "name", "status"])
        assert result == []

    def test_missing_single_field_returns_list_with_field(self) -> None:
        data = {"id": 1, "name": "test"}
        result = validate_required_fields(data, ["id", "name", "status"])
        assert result == ["status"]

    def test_missing_multiple_fields_returns_all_missing(self) -> None:
        data = {"id": 1}
        result = validate_required_fields(data, ["id", "name", "status", "email"])
        assert result == ["name", "status", "email"]

    def test_empty_required_fields_returns_empty_list(self) -> None:
        data = {"id": 1}
        result = validate_required_fields(data, [])
        assert result == []

    def test_empty_data_with_required_fields_returns_all_fields(self) -> None:
        data = {}
        result = validate_required_fields(data, ["id", "name"])
        assert result == ["id", "name"]
