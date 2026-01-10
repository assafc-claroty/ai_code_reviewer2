"""Tests for review components."""

import pytest
from datetime import datetime, timezone

from ai_code_reviewer.schemas.review import (
    Category,
    FileFinding,
    ReviewSummary,
    Severity,
)
from ai_code_reviewer.review.deduplicator import CommentDeduplicator


class TestFileFinding:
    """Tests for FileFinding schema."""

    def test_create_valid_finding(self) -> None:
        """Test creating a valid finding."""
        finding = FileFinding(
            file_path="test.py",
            line_start=10,
            line_end=15,
            severity=Severity.HIGH,
            category=Category.SECURITY,
            message="Potential SQL injection",
            suggestion="Use parameterized queries",
        )
        
        assert finding.file_path == "test.py"
        assert finding.line_start == 10
        assert finding.severity == Severity.HIGH
        assert finding.is_blocking is False

    def test_finding_is_frozen(self) -> None:
        """Test that findings are immutable."""
        finding = FileFinding(
            file_path="test.py",
            line_start=1,
            line_end=1,
            severity=Severity.LOW,
            category=Category.STYLE,
            message="Test",
        )
        
        with pytest.raises(Exception):  # Pydantic raises ValidationError
            finding.message = "Changed"

    @pytest.mark.parametrize(
        "line_start,line_end,is_valid",
        [
            (1, 1, True),
            (1, 10, True),
            (0, 1, False),  # line_start must be >= 1
            (10, 5, True),  # line_end < line_start is allowed (schema doesn't validate this)
        ],
    )
    def test_finding_line_validation(
        self, line_start: int, line_end: int, is_valid: bool
    ) -> None:
        """Test line number validation."""
        from pydantic import ValidationError
        
        try:
            FileFinding(
                file_path="test.py",
                line_start=line_start,
                line_end=line_end,
                severity=Severity.LOW,
                category=Category.STYLE,
                message="Test",
            )
            assert is_valid, "Expected validation error"
        except ValidationError:
            assert not is_valid, "Unexpected validation error"


class TestReviewSummary:
    """Tests for ReviewSummary schema."""

    def test_create_summary(self) -> None:
        """Test creating a review summary."""
        summary = ReviewSummary(
            executive_summary="This MR looks good overall.",
            risk_level=Severity.LOW,
            can_merge=True,
            blocking_issues_count=0,
            total_findings_count=3,
            recommendations=["Consider adding tests"],
        )
        
        assert summary.can_merge is True
        assert summary.blocking_issues_count == 0
        assert len(summary.recommendations) == 1


class TestCommentDeduplicator:
    """Tests for comment deduplication."""

    def test_deduplicate_identical_findings(self) -> None:
        """Test removing identical findings."""
        dedup = CommentDeduplicator()
        
        findings = [
            FileFinding(
                file_path="test.py",
                line_start=10,
                line_end=10,
                severity=Severity.HIGH,
                category=Category.SECURITY,
                message="Issue 1",
            ),
            FileFinding(
                file_path="test.py",
                line_start=10,
                line_end=10,
                severity=Severity.HIGH,
                category=Category.SECURITY,
                message="Issue 1 duplicate",  # Different message but same location/category
            ),
            FileFinding(
                file_path="test.py",
                line_start=20,
                line_end=20,
                severity=Severity.LOW,
                category=Category.STYLE,
                message="Issue 2",
            ),
        ]
        
        unique = dedup.deduplicate_findings(findings)
        
        # First and second have same signature (file:lines:category)
        assert len(unique) == 2

    def test_no_duplicates_returns_all(self) -> None:
        """Test that unique findings are all kept."""
        dedup = CommentDeduplicator()
        
        findings = [
            FileFinding(
                file_path="a.py",
                line_start=1,
                line_end=1,
                severity=Severity.HIGH,
                category=Category.SECURITY,
                message="Issue 1",
            ),
            FileFinding(
                file_path="b.py",
                line_start=1,
                line_end=1,
                severity=Severity.HIGH,
                category=Category.SECURITY,
                message="Issue 2",
            ),
        ]
        
        unique = dedup.deduplicate_findings(findings)
        
        assert len(unique) == 2
