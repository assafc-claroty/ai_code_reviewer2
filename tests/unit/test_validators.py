"""Tests for review validators."""

import json

from ai_code_reviewer.review.validators import (
    MAX_CODE_SNIPPET_LENGTH,
    MAX_MESSAGE_LENGTH,
    MAX_SUGGESTION_LENGTH,
    TRUNCATION_SUFFIX,
    salvage_findings_from_raw_output,
    sanitize_finding_dict,
    truncate_string,
    validate_findings_individually,
)
from ai_code_reviewer.schemas.review import Category, Severity


class TestTruncateString:
    def test_none_returns_none(self) -> None:
        assert truncate_string(None, 100) is None

    def test_short_string_unchanged(self) -> None:
        result = truncate_string("hello", 100)
        assert result == "hello"

    def test_exact_length_unchanged(self) -> None:
        s = "x" * 100
        result = truncate_string(s, 100)
        assert result == s

    def test_long_string_truncated(self) -> None:
        s = "x" * 200
        result = truncate_string(s, 100)
        assert result is not None
        assert len(result) == 100
        assert result.endswith(TRUNCATION_SUFFIX)

    def test_truncation_preserves_start(self) -> None:
        s = "abc" + "x" * 200
        result = truncate_string(s, 50)
        assert result is not None
        assert result.startswith("abc")


class TestSanitizeFindingDict:
    def test_no_truncation_needed(self) -> None:
        finding = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 5,
            "severity": "high",
            "category": "security",
            "message": "Short message",
            "suggestion": "Short suggestion",
            "code_snippet": "x = 1",
        }
        result = sanitize_finding_dict(finding)
        assert result["message"] == "Short message"
        assert result["suggestion"] == "Short suggestion"
        assert result["code_snippet"] == "x = 1"

    def test_truncates_long_message(self) -> None:
        long_message = "x" * (MAX_MESSAGE_LENGTH + 500)
        finding = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 1,
            "severity": "low",
            "category": "style",
            "message": long_message,
        }
        result = sanitize_finding_dict(finding)
        assert len(result["message"]) == MAX_MESSAGE_LENGTH
        assert result["message"].endswith(TRUNCATION_SUFFIX)

    def test_truncates_long_suggestion(self) -> None:
        finding = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 1,
            "severity": "low",
            "category": "style",
            "message": "msg",
            "suggestion": "x" * (MAX_SUGGESTION_LENGTH + 100),
        }
        result = sanitize_finding_dict(finding)
        assert len(result["suggestion"]) == MAX_SUGGESTION_LENGTH

    def test_truncates_long_code_snippet(self) -> None:
        finding = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 1,
            "severity": "low",
            "category": "style",
            "message": "msg",
            "code_snippet": "x" * (MAX_CODE_SNIPPET_LENGTH + 100),
        }
        result = sanitize_finding_dict(finding)
        assert len(result["code_snippet"]) == MAX_CODE_SNIPPET_LENGTH

    def test_handles_missing_optional_fields(self) -> None:
        finding = {
            "file_path": "test.py",
            "line_start": 1,
            "line_end": 1,
            "severity": "low",
            "category": "style",
            "message": "msg",
        }
        result = sanitize_finding_dict(finding)
        assert "suggestion" not in result
        assert "code_snippet" not in result


class TestValidateFindingsIndividually:
    def test_valid_findings_preserved(self) -> None:
        raw_findings = [
            {
                "file_path": "test.py",
                "line_start": 1,
                "line_end": 5,
                "severity": "high",
                "category": "security",
                "message": "Valid finding",
            },
            {
                "file_path": "test2.py",
                "line_start": 10,
                "line_end": 10,
                "severity": "low",
                "category": "style",
                "message": "Another valid finding",
            },
        ]
        result = validate_findings_individually(raw_findings)
        assert len(result) == 2
        assert result[0].file_path == "test.py"
        assert result[1].file_path == "test2.py"

    def test_invalid_findings_filtered(self) -> None:
        raw_findings = [
            {
                "file_path": "test.py",
                "line_start": 1,
                "line_end": 1,
                "severity": "high",
                "category": "security",
                "message": "Valid",
            },
            {
                "file_path": "test.py",
                "line_start": 0,  # Invalid: must be >= 1
                "line_end": 1,
                "severity": "high",
                "category": "security",
                "message": "Invalid line",
            },
        ]
        result = validate_findings_individually(raw_findings)
        assert len(result) == 1
        assert result[0].message == "Valid"

    def test_oversized_fields_truncated_and_validated(self) -> None:
        raw_findings = [
            {
                "file_path": "test.py",
                "line_start": 1,
                "line_end": 1,
                "severity": "high",
                "category": "security",
                "message": "Valid message",
                "code_snippet": "x" * 5000,  # Too long but should be truncated
            },
        ]
        result = validate_findings_individually(raw_findings)
        assert len(result) == 1
        assert len(result[0].code_snippet) == MAX_CODE_SNIPPET_LENGTH  # type: ignore[arg-type]

    def test_empty_list_returns_empty(self) -> None:
        result = validate_findings_individually([])
        assert result == []

    def test_mixed_valid_invalid(self) -> None:
        raw_findings = [
            {
                "file_path": "a.py",
                "line_start": 1,
                "line_end": 1,
                "severity": "high",
                "category": "security",
                "message": "Valid 1",
            },
            {
                "file_path": "",  # Invalid: empty file_path
                "line_start": 1,
                "line_end": 1,
                "severity": "low",
                "category": "style",
                "message": "Invalid",
            },
            {
                "file_path": "b.py",
                "line_start": 5,
                "line_end": 5,
                "severity": "medium",
                "category": "performance",
                "message": "Valid 2",
            },
        ]
        result = validate_findings_individually(raw_findings)
        assert len(result) == 2
        assert result[0].file_path == "a.py"
        assert result[1].file_path == "b.py"


class TestSalvageFindingsFromRawOutput:
    def test_valid_json_with_findings(self) -> None:
        raw_output = json.dumps(
            {
                "findings": [
                    {
                        "file_path": "test.py",
                        "line_start": 1,
                        "line_end": 1,
                        "severity": "high",
                        "category": "security",
                        "message": "Issue found",
                    },
                ]
            }
        )
        result = salvage_findings_from_raw_output(raw_output)
        assert len(result) == 1
        assert result[0].severity == Severity.HIGH
        assert result[0].category == Category.SECURITY

    def test_invalid_json_returns_empty(self) -> None:
        result = salvage_findings_from_raw_output("not json at all")
        assert result == []

    def test_json_without_findings_key(self) -> None:
        result = salvage_findings_from_raw_output('{"other": "data"}')
        assert result == []

    def test_findings_not_a_list(self) -> None:
        result = salvage_findings_from_raw_output('{"findings": "not a list"}')
        assert result == []

    def test_partial_salvage(self) -> None:
        raw_output = json.dumps(
            {
                "findings": [
                    {
                        "file_path": "a.py",
                        "line_start": 1,
                        "line_end": 1,
                        "severity": "high",
                        "category": "security",
                        "message": "Valid",
                    },
                    {
                        "file_path": "b.py",
                        "line_start": -1,  # Invalid
                        "line_end": 1,
                        "severity": "low",
                        "category": "style",
                        "message": "Invalid line",
                    },
                    {
                        "file_path": "c.py",
                        "line_start": 5,
                        "line_end": 10,
                        "severity": "medium",
                        "category": "performance",
                        "message": "Also valid",
                    },
                ]
            }
        )
        result = salvage_findings_from_raw_output(raw_output)
        assert len(result) == 2
        assert result[0].file_path == "a.py"
        assert result[1].file_path == "c.py"

    def test_truncated_json_partial_salvage(self) -> None:
        # Simulate truncated output where JSON might be incomplete but parseable
        raw_output = json.dumps(
            {
                "findings": [
                    {
                        "file_path": "test.py",
                        "line_start": 1,
                        "line_end": 1,
                        "severity": "high",
                        "category": "security",
                        "message": "Found before truncation",
                    },
                ]
            }
        )
        result = salvage_findings_from_raw_output(raw_output)
        assert len(result) == 1

    def test_salvages_with_oversized_fields(self) -> None:
        raw_output = json.dumps(
            {
                "findings": [
                    {
                        "file_path": "test.py",
                        "line_start": 98,
                        "line_end": 586,
                        "severity": "high",
                        "category": "reliability",
                        "message": "x" * 100,
                        "code_snippet": "x" * 5000,  # Way over 2000 limit
                    },
                ]
            }
        )
        result = salvage_findings_from_raw_output(raw_output)
        assert len(result) == 1
        assert result[0].code_snippet is not None
        assert len(result[0].code_snippet) == MAX_CODE_SNIPPET_LENGTH
