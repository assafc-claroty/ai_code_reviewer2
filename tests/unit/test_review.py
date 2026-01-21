"""Tests for review components."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import ValidationError

from ai_code_reviewer.review.deduplicator import CommentDeduplicator
from ai_code_reviewer.review.orchestrator import ReviewOrchestrator
from ai_code_reviewer.schemas.mr import (
    Author,
    DiffRefs,
    MergeRequest,
    MergeRequestState,
    MRChanges,
    ReviewRequest,
)
from ai_code_reviewer.schemas.review import (
    Category,
    FileFinding,
    ReviewRunStatus,
    ReviewSummary,
    Severity,
)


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

        with pytest.raises(ValidationError):  # Pydantic frozen models raise ValidationError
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
    def test_finding_line_validation(self, line_start: int, line_end: int, is_valid: bool) -> None:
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


class TestReviewOrchestratorStateCheck:
    """Tests for orchestrator MR state validation."""

    @pytest.fixture
    def mock_context_fetcher(self) -> AsyncMock:
        return AsyncMock()

    @pytest.fixture
    def mock_model_client(self) -> Mock:
        client = Mock()
        client.model_name = "test-model"
        return client

    @pytest.fixture
    def mock_comment_publisher(self) -> AsyncMock:
        return AsyncMock()

    @pytest.fixture
    def mock_prompt_store(self) -> Mock:
        return Mock()

    @pytest.fixture
    def orchestrator(
        self,
        mock_context_fetcher: AsyncMock,
        mock_model_client: Mock,
        mock_comment_publisher: AsyncMock,
        mock_prompt_store: Mock,
    ) -> ReviewOrchestrator:
        return ReviewOrchestrator(
            context_fetcher=mock_context_fetcher,
            model_client=mock_model_client,
            comment_publisher=mock_comment_publisher,
            prompt_store=mock_prompt_store,
        )

    @pytest.fixture
    def sample_review_request(self) -> ReviewRequest:
        return ReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
            project_path="org/repo",
            action="open",
            sha="a" * 40,
            source_branch="feature/test",
            target_branch="main",
            title="Test MR",
            author_username="testuser",
            force=False,
        )

    def _create_mr_with_state(self, state: str) -> MergeRequest:
        now = datetime.now(UTC)
        return MergeRequest(
            id=1,
            iid=456,
            project_id=123,
            title="Test MR",
            state=state,
            source_branch="feature/test",
            target_branch="main",
            author=Author(id=1, username="testuser", name="Test User"),
            created_at=now,
            updated_at=now,
            web_url="https://gitlab.com/org/repo/-/merge_requests/456",
            sha="a" * 40,
            diff_refs=DiffRefs(
                base_sha="b" * 40,
                head_sha="a" * 40,
                start_sha="c" * 40,
            ),
        )

    @pytest.mark.asyncio
    async def test_review_skipped_for_closed_mr(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
    ) -> None:
        closed_mr = self._create_mr_with_state(MergeRequestState.CLOSED)
        mock_context_fetcher.get_merge_request.return_value = closed_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.SKIPPED
        assert result.skip_reason == "MR is closed"
        assert result.result is None

    @pytest.mark.asyncio
    async def test_review_skipped_for_merged_mr(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
    ) -> None:
        merged_mr = self._create_mr_with_state(MergeRequestState.MERGED)
        mock_context_fetcher.get_merge_request.return_value = merged_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.SKIPPED
        assert result.skip_reason == "MR is merged"
        assert result.result is None

    @pytest.mark.asyncio
    async def test_review_proceeds_for_opened_mr(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
    ) -> None:
        opened_mr = self._create_mr_with_state(MergeRequestState.OPENED)
        mock_context_fetcher.get_merge_request.return_value = opened_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.COMPLETED
        assert result.skip_reason is None


class TestMergeRequestStateEnum:
    """Tests for MergeRequestState enum."""

    def test_state_values(self) -> None:
        assert MergeRequestState.OPENED == "opened"
        assert MergeRequestState.CLOSED == "closed"
        assert MergeRequestState.MERGED == "merged"

    def test_state_is_str(self) -> None:
        assert isinstance(MergeRequestState.OPENED, str)
        assert isinstance(MergeRequestState.CLOSED, str)
        assert isinstance(MergeRequestState.MERGED, str)

    def test_state_from_string(self) -> None:
        assert MergeRequestState("opened") == MergeRequestState.OPENED
        assert MergeRequestState("closed") == MergeRequestState.CLOSED
        assert MergeRequestState("merged") == MergeRequestState.MERGED

    def test_invalid_state_raises_error(self) -> None:
        with pytest.raises(ValueError):
            MergeRequestState("invalid")
