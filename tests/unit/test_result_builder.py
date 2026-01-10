"""Unit tests for ReviewResultBuilder."""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from ai_code_reviewer.review.file_reviewer import FileReviewResult
from ai_code_reviewer.review.formatter import ReviewFormatter
from ai_code_reviewer.review.result_builder import ReviewResultBuilder, create_result_builder
from ai_code_reviewer.review.synthesizer import SynthesisResult
from ai_code_reviewer.schemas.mr import Author, DiffRefs, MergeRequest
from ai_code_reviewer.schemas.review import Category, CrossFileIssue, FileFinding, Severity


@pytest.fixture
def mock_formatter() -> Mock:
    """Create a mock formatter."""
    formatter = Mock(spec=ReviewFormatter)
    formatter.format_inline_comment.return_value = "Formatted comment"
    return formatter


@pytest.fixture
def sample_mr() -> MergeRequest:
    """Create a sample merge request."""
    return MergeRequest(
        id=999,
        iid=123,
        project_id=456,
        title="Test MR",
        description="Test description",
        state="opened",
        source_branch="feature/test",
        target_branch="main",
        author=Author(id=1, username="test-user", name="Test User"),
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
        web_url="https://gitlab.com/test/project/-/merge_requests/123",
        sha="abc123def456ghi789abc123def456ghi789abcd",
        diff_refs=DiffRefs(
            base_sha="abc123def456ghi789abc123def456ghi789abcd",
            start_sha="def456abc123ghi789abc123def456ghi789abcd",
            head_sha="ghi789abc123def456abc123def456ghi789abcd",
        ),
    )


@pytest.fixture
def sample_finding() -> FileFinding:
    """Create a sample finding."""
    return FileFinding(
        file_path="src/test.py",
        line_start=10,
        line_end=15,
        severity=Severity.HIGH,
        category=Category.SECURITY,
        message="Potential security issue",
        suggestion="Fix the security issue",
        code_snippet="vulnerable_code()",
        is_blocking=True,
    )


@pytest.fixture
def sample_file_result(sample_finding: FileFinding) -> FileReviewResult:
    """Create a sample file review result."""
    return FileReviewResult(
        findings=[sample_finding],
        input_tokens=100,
        output_tokens=50,
    )


@pytest.fixture
def sample_synthesis() -> SynthesisResult:
    """Create a sample synthesis result."""
    return SynthesisResult(
        summary="Overall review summary",
        risk_level="high",
        can_merge=False,
        cross_file_issues=[
            CrossFileIssue(
                files=["src/test.py", "src/other.py"],
                severity=Severity.MEDIUM,
                category=Category.ARCHITECTURE,
                message="Cross-file issue 1",
                description="Detailed description of the cross-file issue",
            )
        ],
        recommendations=["Fix the security issue", "Add more tests"],
        input_tokens=200,
        output_tokens=100,
    )


class TestReviewResultBuilder:
    """Tests for ReviewResultBuilder class."""

    def test_build_creates_review_result(
        self,
        mock_formatter: Mock,
        sample_mr: MergeRequest,
        sample_file_result: FileReviewResult,
        sample_synthesis: SynthesisResult,
    ) -> None:
        """Test building a complete review result."""
        builder = ReviewResultBuilder(mock_formatter)

        result = builder.build(
            run_id="run_123",
            mr=sample_mr,
            file_results=[sample_file_result],
            synthesis=sample_synthesis,
        )

        assert result.run_id == "run_123"
        assert result.mr_iid == 123
        assert result.project_id == 456
        assert len(result.file_findings) == 1
        assert result.summary.executive_summary == "Overall review summary"
        assert result.summary.risk_level == Severity.HIGH
        assert result.summary.can_merge is False
        assert result.summary.blocking_issues_count == 1
        assert result.summary.total_findings_count == 1
        assert len(result.cross_file_issues) == 1
        assert len(result.inline_comments) == 1

    def test_build_with_multiple_file_results(
        self,
        mock_formatter: Mock,
        sample_mr: MergeRequest,
        sample_finding: FileFinding,
        sample_synthesis: SynthesisResult,
    ) -> None:
        """Test building result with multiple files."""
        builder = ReviewResultBuilder(mock_formatter)

        # Create multiple findings
        finding2 = FileFinding(
            file_path="src/other.py",
            line_start=5,
            line_end=5,
            severity=Severity.LOW,
            category=Category.STYLE,
            message="Style issue",
            is_blocking=False,
        )

        file_results = [
            FileReviewResult(findings=[sample_finding], input_tokens=100, output_tokens=50),
            FileReviewResult(findings=[finding2], input_tokens=80, output_tokens=40),
        ]

        result = builder.build(
            run_id="run_456",
            mr=sample_mr,
            file_results=file_results,
            synthesis=sample_synthesis,
        )

        assert len(result.file_findings) == 2
        assert result.summary.total_findings_count == 2
        assert result.summary.blocking_issues_count == 1  # Only one is blocking
        assert len(result.inline_comments) == 2

    def test_build_with_no_findings(
        self,
        mock_formatter: Mock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test building result with no findings."""
        builder = ReviewResultBuilder(mock_formatter)

        synthesis = SynthesisResult(
            summary="All good!",
            risk_level="low",
            can_merge=True,
            cross_file_issues=[],
            recommendations=[],
            input_tokens=100,
            output_tokens=50,
        )

        result = builder.build(
            run_id="run_789",
            mr=sample_mr,
            file_results=[FileReviewResult(findings=[], input_tokens=0, output_tokens=0)],
            synthesis=synthesis,
        )

        assert len(result.file_findings) == 0
        assert result.summary.total_findings_count == 0
        assert result.summary.blocking_issues_count == 0
        assert result.summary.can_merge is True
        assert len(result.inline_comments) == 0

    def test_build_empty_creates_empty_result(
        self,
        mock_formatter: Mock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test building an empty result for MRs with no changes."""
        builder = ReviewResultBuilder(mock_formatter)

        result = builder.build_empty(run_id="run_empty", mr=sample_mr)

        assert result.run_id == "run_empty"
        assert result.mr_iid == 123
        assert result.project_id == 456
        assert result.summary.executive_summary == "No changes to review."
        assert result.summary.risk_level == Severity.INFO
        assert result.summary.can_merge is True
        assert result.summary.blocking_issues_count == 0
        assert result.summary.total_findings_count == 0
        assert len(result.file_findings) == 0
        assert len(result.cross_file_issues) == 0
        assert len(result.inline_comments) == 0

    def test_inline_comment_generation(
        self,
        mock_formatter: Mock,
        sample_mr: MergeRequest,
        sample_file_result: FileReviewResult,
        sample_synthesis: SynthesisResult,
    ) -> None:
        """Test that inline comments are properly generated."""
        builder = ReviewResultBuilder(mock_formatter)

        result = builder.build(
            run_id="run_inline",
            mr=sample_mr,
            file_results=[sample_file_result],
            synthesis=sample_synthesis,
        )

        assert len(result.inline_comments) == 1
        comment = result.inline_comments[0]
        assert comment.file_path == "src/test.py"
        assert comment.line == 10
        assert comment.body == "Formatted comment"
        assert comment.finding_id == "run_inline_0"
        mock_formatter.format_inline_comment.assert_called_once()

    def test_summary_recommendations(
        self,
        mock_formatter: Mock,
        sample_mr: MergeRequest,
        sample_file_result: FileReviewResult,
        sample_synthesis: SynthesisResult,
    ) -> None:
        """Test that recommendations are included in summary."""
        builder = ReviewResultBuilder(mock_formatter)

        result = builder.build(
            run_id="run_recs",
            mr=sample_mr,
            file_results=[sample_file_result],
            synthesis=sample_synthesis,
        )

        assert len(result.summary.recommendations) == 2
        assert "Fix the security issue" in result.summary.recommendations


class TestCreateResultBuilder:
    """Tests for create_result_builder factory function."""

    def test_creates_builder_instance(self, mock_formatter: Mock) -> None:
        """Test that factory creates a builder instance."""
        builder = create_result_builder(mock_formatter)

        assert isinstance(builder, ReviewResultBuilder)

    def test_builder_uses_provided_formatter(
        self,
        mock_formatter: Mock,
        sample_mr: MergeRequest,
        sample_file_result: FileReviewResult,
        sample_synthesis: SynthesisResult,
    ) -> None:
        """Test that the created builder uses the provided formatter."""
        builder = create_result_builder(mock_formatter)

        result = builder.build(
            run_id="run_factory",
            mr=sample_mr,
            file_results=[sample_file_result],
            synthesis=sample_synthesis,
        )

        assert len(result.inline_comments) == 1
        mock_formatter.format_inline_comment.assert_called_once()
