from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from ai_code_reviewer.context.builder import ContextBuilder, create_context_builder
from ai_code_reviewer.schemas.context import ContextConfig
from ai_code_reviewer.schemas.mr import Author, ChangedFile, DiffRefs, MergeRequest, MRChanges
from ai_code_reviewer.utils.time import FixedTimeProvider


class TestContextBuilder:
    @pytest.fixture
    def fixed_time(self) -> datetime:
        return datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    @pytest.fixture
    def time_provider(self, fixed_time: datetime) -> FixedTimeProvider:
        return FixedTimeProvider(fixed_time)

    @pytest.fixture
    def mock_context_fetcher(self) -> AsyncMock:
        fetcher = AsyncMock()
        fetcher.get_file_content = AsyncMock()
        return fetcher

    @pytest.fixture
    def sample_mr(self, fixed_time: datetime) -> MergeRequest:
        return MergeRequest(
            id=1,
            iid=456,
            project_id=123,
            title="Test MR",
            description="Test description",
            state="opened",
            source_branch="feature/test",
            target_branch="main",
            author=Author(id=1, username="testuser", name="Test User"),
            created_at=fixed_time,
            updated_at=fixed_time,
            web_url="https://gitlab.com/org/repo/-/merge_requests/456",
            sha="a" * 40,
            labels=["bug", "feature"],
            diff_refs=DiffRefs(
                base_sha="b" * 40,
                head_sha="a" * 40,
                start_sha="c" * 40,
            ),
        )

    @pytest.fixture
    def sample_changes(self) -> MRChanges:
        return MRChanges(
            changes=[
                ChangedFile(
                    old_path="test.py",
                    new_path="test.py",
                    diff="@@ -1,3 +1,3 @@\n-old\n+new",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
            ]
        )

    @pytest.fixture
    def context_builder(
        self,
        mock_context_fetcher: AsyncMock,
        time_provider: FixedTimeProvider,
    ) -> ContextBuilder:
        config = ContextConfig(include_readme=False, include_contributing=False)
        return ContextBuilder(
            context_fetcher=mock_context_fetcher,
            config=config,
            time_provider=time_provider,
        )

    @pytest.mark.asyncio
    async def test_build_creates_context_artifact(
        self,
        context_builder: ContextBuilder,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        sample_changes: MRChanges,
        fixed_time: datetime,
    ) -> None:
        mock_context_fetcher.get_file_content.return_value = "print('hello')"

        context = await context_builder.build(sample_mr, sample_changes, "run_123")

        assert context.run_id == "run_123"
        assert context.created_at == fixed_time
        assert context.mr_metadata.title == "Test MR"
        assert context.mr_metadata.author == "testuser"
        assert context.mr_metadata.source_branch == "feature/test"
        assert context.mr_metadata.target_branch == "main"
        assert context.mr_metadata.labels == ["bug", "feature"]

    @pytest.mark.asyncio
    async def test_build_creates_diff_context(
        self,
        context_builder: ContextBuilder,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        sample_changes: MRChanges,
    ) -> None:
        mock_context_fetcher.get_file_content.return_value = "print('hello')"

        context = await context_builder.build(sample_mr, sample_changes, "run_123")

        assert len(context.diff_context.changed_files) == 1
        assert context.diff_context.changed_files[0].path == "test.py"
        assert context.diff_context.changed_files[0].language == "python"
        assert context.diff_context.total_files == 1

    @pytest.mark.asyncio
    async def test_build_fetches_file_content(
        self,
        context_builder: ContextBuilder,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        sample_changes: MRChanges,
    ) -> None:
        mock_context_fetcher.get_file_content.return_value = "print('hello')"

        context = await context_builder.build(sample_mr, sample_changes, "run_123")

        assert mock_context_fetcher.get_file_content.call_count == 1
        mock_context_fetcher.get_file_content.assert_any_call(
            project_id=123,
            file_path="test.py",
            ref="a" * 40,
        )
        assert context.diff_context.changed_files[0].content == "print('hello')"

    @pytest.mark.asyncio
    async def test_build_handles_file_content_fetch_error(
        self,
        context_builder: ContextBuilder,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        sample_changes: MRChanges,
    ) -> None:
        mock_context_fetcher.get_file_content.side_effect = Exception("File not found")

        context = await context_builder.build(sample_mr, sample_changes, "run_123")

        assert len(context.diff_context.changed_files) == 1
        assert context.diff_context.changed_files[0].content == "@@ -1,3 +1,3 @@\n-old\n+new"

    @pytest.mark.asyncio
    async def test_build_skips_deleted_files(
        self,
        context_builder: ContextBuilder,
        sample_mr: MergeRequest,
    ) -> None:
        changes_with_deleted = MRChanges(
            changes=[
                ChangedFile(
                    old_path="deleted.py",
                    new_path="deleted.py",
                    diff="@@ -1,3 +0,0 @@\n-deleted",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=True,
                ),
            ]
        )

        context = await context_builder.build(sample_mr, changes_with_deleted, "run_123")

        assert len(context.diff_context.changed_files) == 0

    @pytest.mark.asyncio
    async def test_build_includes_readme_when_configured(
        self,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        sample_changes: MRChanges,
        time_provider: FixedTimeProvider,
    ) -> None:
        config = ContextConfig(include_readme=True)
        builder = ContextBuilder(
            context_fetcher=mock_context_fetcher,
            config=config,
            time_provider=time_provider,
        )
        mock_context_fetcher.get_file_content.side_effect = [
            "print('hello')",
            "# README",
        ]

        context = await builder.build(sample_mr, sample_changes, "run_123")

        assert context.repo_context.readme == "# README"

    @pytest.mark.asyncio
    async def test_build_handles_missing_readme(
        self,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        sample_changes: MRChanges,
        time_provider: FixedTimeProvider,
    ) -> None:
        config = ContextConfig(include_readme=True)
        builder = ContextBuilder(
            context_fetcher=mock_context_fetcher,
            config=config,
            time_provider=time_provider,
        )
        mock_context_fetcher.get_file_content.side_effect = [
            "print('hello')",
            Exception("README not found"),
        ]

        context = await builder.build(sample_mr, sample_changes, "run_123")

        assert context.repo_context.readme is None

    @pytest.mark.asyncio
    async def test_build_counts_diff_lines(
        self,
        context_builder: ContextBuilder,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        changes_with_lines = MRChanges(
            changes=[
                ChangedFile(
                    old_path="test.py",
                    new_path="test.py",
                    diff="@@ -1,3 +1,5 @@\n-old1\n-old2\n+new1\n+new2\n+new3",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
            ]
        )
        mock_context_fetcher.get_file_content.return_value = "print('hello')"

        context = await context_builder.build(sample_mr, changes_with_lines, "run_123")

        assert context.diff_context.total_additions == 3
        assert context.diff_context.total_deletions == 2

    @pytest.mark.asyncio
    async def test_build_estimates_tokens(
        self,
        context_builder: ContextBuilder,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        sample_changes: MRChanges,
    ) -> None:
        mock_context_fetcher.get_file_content.return_value = "print('hello world')"

        context = await context_builder.build(sample_mr, sample_changes, "run_123")

        assert context.total_tokens > 0
        assert context.diff_context.changed_files[0].token_count > 0

    @pytest.mark.asyncio
    async def test_create_context_builder_factory(
        self,
        mock_context_fetcher: AsyncMock,
        time_provider: FixedTimeProvider,
    ) -> None:
        builder = create_context_builder(
            context_fetcher=mock_context_fetcher,
            time_provider=time_provider,
        )

        assert isinstance(builder, ContextBuilder)
        assert builder._fetcher == mock_context_fetcher
        assert builder._time_provider == time_provider

    @pytest.mark.asyncio
    async def test_build_skips_unknown_language_when_configured(
        self,
        mock_context_fetcher: AsyncMock,
        sample_mr: MergeRequest,
        time_provider: FixedTimeProvider,
    ) -> None:
        config = ContextConfig(
            skip_unknown_language=True,
            include_readme=False,
            include_contributing=False,
        )
        builder = ContextBuilder(
            context_fetcher=mock_context_fetcher,
            config=config,
            time_provider=time_provider,
        )
        changes_with_unknown = MRChanges(
            changes=[
                ChangedFile(
                    old_path="test.xyz",
                    new_path="test.xyz",
                    diff="@@ -1,3 +1,3 @@\n-old\n+new",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
            ]
        )

        context = await builder.build(sample_mr, changes_with_unknown, "run_123")

        assert len(context.diff_context.changed_files) == 0
