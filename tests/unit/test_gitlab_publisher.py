"""Tests for GitLab comment publisher."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_code_reviewer.platforms.gitlab.publisher import GitLabPublisher
from ai_code_reviewer.schemas.mr import ChangedFile, MRChanges
from ai_code_reviewer.schemas.review import InlineComment
from ai_code_reviewer.utils.diff import DiffLineInfo, FileDiffMapping, LineType


class TestGitLabPublisherBuildPosition:
    """Tests for _build_position method."""

    @pytest.fixture
    def publisher(self) -> GitLabPublisher:
        """Create publisher with mock client."""
        mock_client = MagicMock()
        return GitLabPublisher(comment_client=mock_client)

    @pytest.fixture
    def diff_refs(self) -> dict[str, str]:
        """Create sample diff refs."""
        return {
            "base_sha": "base123",
            "start_sha": "start123",
            "head_sha": "head123",
        }

    def test_build_position_added_line(
        self, publisher: GitLabPublisher, diff_refs: dict[str, str]
    ) -> None:
        """Test building position for an added line."""
        comment = InlineComment(
            file_path="test.py",
            line=5,
            body="Test comment",
            finding_id="f1",
        )
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={5: DiffLineInfo(LineType.ADDED, None, 5)},
            )
        }

        position = publisher._build_position(comment, diff_refs, diff_mappings)

        assert position is not None
        assert position.new_line == 5
        assert position.old_line is None
        assert position.base_sha == "base123"
        assert position.head_sha == "head123"

    def test_build_position_context_line(
        self, publisher: GitLabPublisher, diff_refs: dict[str, str]
    ) -> None:
        """Test building position for a context line."""
        comment = InlineComment(
            file_path="test.py",
            line=10,
            body="Test comment",
            finding_id="f2",
        )
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={10: DiffLineInfo(LineType.CONTEXT, 8, 10)},
            )
        }

        position = publisher._build_position(comment, diff_refs, diff_mappings)

        assert position is not None
        assert position.new_line == 10
        assert position.old_line == 8

    def test_build_position_line_not_in_diff(
        self, publisher: GitLabPublisher, diff_refs: dict[str, str]
    ) -> None:
        """Test building position for line not in diff returns None."""
        comment = InlineComment(
            file_path="test.py",
            line=100,
            body="Test comment",
            finding_id="f3",
        )
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={5: DiffLineInfo(LineType.ADDED, None, 5)},
            )
        }

        position = publisher._build_position(comment, diff_refs, diff_mappings)

        assert position is None

    def test_build_position_file_not_in_mappings(
        self, publisher: GitLabPublisher, diff_refs: dict[str, str]
    ) -> None:
        """Test building position when file has no mapping (fallback behavior)."""
        comment = InlineComment(
            file_path="unknown.py",
            line=5,
            body="Test comment",
            finding_id="f4",
        )
        diff_mappings: dict[str, FileDiffMapping] = {}

        position = publisher._build_position(comment, diff_refs, diff_mappings)

        assert position is not None
        assert position.new_line == 5
        assert position.old_line is None


class TestGitLabPublisherBuildDiffMappings:
    """Tests for _build_diff_mappings method."""

    @pytest.fixture
    def publisher(self) -> GitLabPublisher:
        """Create publisher with mock client."""
        mock_client = MagicMock()
        return GitLabPublisher(comment_client=mock_client)

    def test_build_mappings_single_file(self, publisher: GitLabPublisher) -> None:
        """Test building mappings for a single file."""
        mr_changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="test.py",
                    new_path="test.py",
                    diff="""@@ -1,2 +1,3 @@
 line 1
+new line
 line 2
""",
                )
            ]
        )

        mappings = publisher._build_diff_mappings(mr_changes)

        assert "test.py" in mappings
        assert mappings["test.py"].has_new_line(1)
        assert mappings["test.py"].has_new_line(2)
        assert mappings["test.py"].has_new_line(3)

    def test_build_mappings_renamed_file(self, publisher: GitLabPublisher) -> None:
        """Test building mappings for a renamed file."""
        mr_changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="old_name.py",
                    new_path="new_name.py",
                    renamed_file=True,
                    diff="""@@ -1,2 +1,2 @@
 line 1
 line 2
""",
                )
            ]
        )

        mappings = publisher._build_diff_mappings(mr_changes)

        assert "new_name.py" in mappings
        assert "old_name.py" in mappings
        assert mappings["new_name.py"] is mappings["old_name.py"]

    def test_build_mappings_multiple_files(self, publisher: GitLabPublisher) -> None:
        """Test building mappings for multiple files."""
        mr_changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="file1.py",
                    new_path="file1.py",
                    diff="""@@ -1,1 +1,2 @@
 line 1
+new line
""",
                ),
                ChangedFile(
                    old_path="file2.py",
                    new_path="file2.py",
                    diff="""@@ -1,1 +1,1 @@
 only context
""",
                ),
            ]
        )

        mappings = publisher._build_diff_mappings(mr_changes)

        assert len(mappings) == 2
        assert "file1.py" in mappings
        assert "file2.py" in mappings


class TestGitLabPublisherTryPublishComment:
    """Tests for _try_publish_comment method."""

    @pytest.fixture
    def mock_client(self) -> AsyncMock:
        """Create mock GitLab client."""
        client = AsyncMock()
        client.create_mr_discussion = AsyncMock()
        return client

    @pytest.fixture
    def publisher(self, mock_client: AsyncMock) -> GitLabPublisher:
        """Create publisher with mock client."""
        return GitLabPublisher(comment_client=mock_client)

    @pytest.fixture
    def diff_refs(self) -> dict[str, str]:
        """Create sample diff refs."""
        return {
            "base_sha": "base123",
            "start_sha": "start123",
            "head_sha": "head123",
        }

    @pytest.mark.asyncio
    async def test_skip_duplicate_comment(
        self, publisher: GitLabPublisher, mock_client: AsyncMock, diff_refs: dict[str, str]
    ) -> None:
        """Test that duplicate comments are skipped."""
        comment = InlineComment(
            file_path="test.py",
            line=5,
            body="Test",
            finding_id="f1",
        )
        signature = publisher._generate_comment_signature(comment)
        existing_signatures = {signature}

        result = await publisher._try_publish_comment(
            comment=comment,
            diff_refs=diff_refs,
            existing_signatures=existing_signatures,
            project_id=1,
            mr_iid=2,
            diff_mappings={},
        )

        assert result is False
        mock_client.create_mr_discussion.assert_not_called()

    @pytest.mark.asyncio
    async def test_skip_line_not_in_diff(
        self, publisher: GitLabPublisher, mock_client: AsyncMock, diff_refs: dict[str, str]
    ) -> None:
        """Test that comments on lines not in diff are skipped."""
        comment = InlineComment(
            file_path="test.py",
            line=100,
            body="Test",
            finding_id="f1",
        )
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={5: DiffLineInfo(LineType.ADDED, None, 5)},
            )
        }

        result = await publisher._try_publish_comment(
            comment=comment,
            diff_refs=diff_refs,
            existing_signatures=set(),
            project_id=1,
            mr_iid=2,
            diff_mappings=diff_mappings,
        )

        assert result is False
        mock_client.create_mr_discussion.assert_not_called()

    @pytest.mark.asyncio
    async def test_publish_valid_comment(
        self, publisher: GitLabPublisher, mock_client: AsyncMock, diff_refs: dict[str, str]
    ) -> None:
        """Test successful comment publication."""
        comment = InlineComment(
            file_path="test.py",
            line=5,
            body="Test comment",
            finding_id="f1",
        )
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={5: DiffLineInfo(LineType.ADDED, None, 5)},
            )
        }

        result = await publisher._try_publish_comment(
            comment=comment,
            diff_refs=diff_refs,
            existing_signatures=set(),
            project_id=1,
            mr_iid=2,
            diff_mappings=diff_mappings,
        )

        assert result is True
        mock_client.create_mr_discussion.assert_called_once()

    @pytest.mark.asyncio
    async def test_handle_api_error(
        self, publisher: GitLabPublisher, mock_client: AsyncMock, diff_refs: dict[str, str]
    ) -> None:
        """Test handling API errors gracefully."""
        comment = InlineComment(
            file_path="test.py",
            line=5,
            body="Test",
            finding_id="f1",
        )
        mock_client.create_mr_discussion.side_effect = Exception("API Error")

        result = await publisher._try_publish_comment(
            comment=comment,
            diff_refs=diff_refs,
            existing_signatures=set(),
            project_id=1,
            mr_iid=2,
            diff_mappings={},
        )

        assert result is False
