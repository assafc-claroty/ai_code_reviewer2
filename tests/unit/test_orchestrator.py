from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import pytest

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
    ReviewRunStatus,
)
from ai_code_reviewer.utils.time import FixedTimeProvider


class TestReviewOrchestrator:
    @pytest.fixture
    def fixed_time(self) -> datetime:
        return datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    @pytest.fixture
    def time_provider(self, fixed_time: datetime) -> FixedTimeProvider:
        return FixedTimeProvider(fixed_time)

    @pytest.fixture
    def mock_context_fetcher(self) -> AsyncMock:
        fetcher = AsyncMock()
        fetcher.get_merge_request = AsyncMock()
        fetcher.get_merge_request_changes = AsyncMock()
        fetcher.get_file_content = AsyncMock()
        return fetcher

    @pytest.fixture
    def mock_model_client(self) -> Mock:
        client = Mock()
        client.model_name = "test-model"
        return client

    @pytest.fixture
    def mock_comment_publisher(self) -> AsyncMock:
        publisher = AsyncMock()
        publisher.publish_summary = AsyncMock()
        publisher.publish_inline_comments = AsyncMock()
        return publisher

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
        time_provider: FixedTimeProvider,
    ) -> ReviewOrchestrator:
        return ReviewOrchestrator(
            context_fetcher=mock_context_fetcher,
            model_client=mock_model_client,
            comment_publisher=mock_comment_publisher,
            prompt_store=mock_prompt_store,
            time_provider=time_provider,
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

    def _create_mr_with_state(self, state: str, fixed_time: datetime) -> MergeRequest:
        return MergeRequest(
            id=1,
            iid=456,
            project_id=123,
            title="Test MR",
            state=state,
            source_branch="feature/test",
            target_branch="main",
            author=Author(id=1, username="testuser", name="Test User"),
            created_at=fixed_time,
            updated_at=fixed_time,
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
        fixed_time: datetime,
    ) -> None:
        closed_mr = self._create_mr_with_state(MergeRequestState.CLOSED, fixed_time)
        mock_context_fetcher.get_merge_request.return_value = closed_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.SKIPPED
        assert result.skip_reason == "MR is closed"
        assert result.result is None
        assert result.completed_at == fixed_time

    @pytest.mark.asyncio
    async def test_review_skipped_for_merged_mr(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
        fixed_time: datetime,
    ) -> None:
        merged_mr = self._create_mr_with_state(MergeRequestState.MERGED, fixed_time)
        mock_context_fetcher.get_merge_request.return_value = merged_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.SKIPPED
        assert result.skip_reason == "MR is merged"
        assert result.result is None
        assert result.completed_at == fixed_time

    @pytest.mark.asyncio
    async def test_review_handles_empty_changes(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
        fixed_time: datetime,
    ) -> None:
        opened_mr = self._create_mr_with_state(MergeRequestState.OPENED, fixed_time)
        mock_context_fetcher.get_merge_request.return_value = opened_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.COMPLETED
        assert result.skip_reason is None
        assert result.result is not None
        assert result.result.summary.total_findings_count == 0
        assert result.metrics is not None
        assert result.metrics.files_reviewed == 0

    @pytest.mark.asyncio
    async def test_review_handles_fetch_error(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
        fixed_time: datetime,
    ) -> None:
        mock_context_fetcher.get_merge_request.side_effect = Exception("API error")

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.FAILED
        assert "API error" in result.error
        assert result.completed_at == fixed_time

    @pytest.mark.asyncio
    async def test_review_handles_changes_fetch_error(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
        fixed_time: datetime,
    ) -> None:
        opened_mr = self._create_mr_with_state(MergeRequestState.OPENED, fixed_time)
        mock_context_fetcher.get_merge_request.return_value = opened_mr
        mock_context_fetcher.get_merge_request_changes.side_effect = Exception(
            "Changes fetch failed"
        )

        result = await orchestrator.review(sample_review_request)

        assert result.status == ReviewRunStatus.FAILED
        assert "Changes fetch failed" in result.error
        assert result.completed_at == fixed_time

    @pytest.mark.asyncio
    async def test_review_creates_run_with_correct_timestamps(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
        fixed_time: datetime,
    ) -> None:
        opened_mr = self._create_mr_with_state(MergeRequestState.OPENED, fixed_time)
        mock_context_fetcher.get_merge_request.return_value = opened_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.created_at == fixed_time
        assert result.completed_at == fixed_time

    @pytest.mark.asyncio
    async def test_review_sets_correct_trigger(
        self,
        orchestrator: ReviewOrchestrator,
        mock_context_fetcher: AsyncMock,
        sample_review_request: ReviewRequest,
    ) -> None:
        from ai_code_reviewer.schemas.review import ReviewTrigger

        opened_mr = self._create_mr_with_state(MergeRequestState.OPENED, datetime.now(UTC))
        mock_context_fetcher.get_merge_request.return_value = opened_mr
        mock_context_fetcher.get_merge_request_changes.return_value = MRChanges(changes=[])

        result = await orchestrator.review(sample_review_request)

        assert result.trigger == ReviewTrigger.WEBHOOK

    @pytest.mark.asyncio
    async def test_is_mr_reviewable_returns_true_for_opened(
        self,
        orchestrator: ReviewOrchestrator,
        fixed_time: datetime,
    ) -> None:
        opened_mr = self._create_mr_with_state(MergeRequestState.OPENED, fixed_time)
        assert orchestrator._is_mr_reviewable(opened_mr) is True

    @pytest.mark.asyncio
    async def test_is_mr_reviewable_returns_false_for_closed(
        self,
        orchestrator: ReviewOrchestrator,
        fixed_time: datetime,
    ) -> None:
        closed_mr = self._create_mr_with_state(MergeRequestState.CLOSED, fixed_time)
        assert orchestrator._is_mr_reviewable(closed_mr) is False

    @pytest.mark.asyncio
    async def test_is_mr_reviewable_returns_false_for_merged(
        self,
        orchestrator: ReviewOrchestrator,
        fixed_time: datetime,
    ) -> None:
        merged_mr = self._create_mr_with_state(MergeRequestState.MERGED, fixed_time)
        assert orchestrator._is_mr_reviewable(merged_mr) is False

    @pytest.mark.asyncio
    async def test_is_mr_reviewable_handles_unknown_state(
        self,
        orchestrator: ReviewOrchestrator,
        fixed_time: datetime,
    ) -> None:
        mr = self._create_mr_with_state("unknown_state", fixed_time)
        assert orchestrator._is_mr_reviewable(mr) is True
