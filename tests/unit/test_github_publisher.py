"""Tests for GitHub comment publisher."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_code_reviewer.platforms.github.publisher import GitHubPublisher, create_publisher
from ai_code_reviewer.schemas.mr import Author, ChangedFile, Discussion, MRChanges, Note
from ai_code_reviewer.schemas.review import InlineComment
from ai_code_reviewer.utils.diff import DiffLineInfo, FileDiffMapping, LineType

DT_NOW = datetime.now(tz=UTC)


class TestGitHubPublisherResolveLine:
    @pytest.fixture
    def publisher(self) -> GitHubPublisher:
        return GitHubPublisher(comment_client=MagicMock())

    def test_resolve_line_added_returns_new_line(self, publisher: GitHubPublisher) -> None:
        comment = InlineComment(file_path="test.py", line=5, body="Comment", finding_id="f1")
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={5: DiffLineInfo(LineType.ADDED, None, 5)},
            )
        }
        assert publisher._resolve_line(comment, diff_mappings) == 5

    def test_resolve_line_not_in_diff_returns_none(self, publisher: GitHubPublisher) -> None:
        comment = InlineComment(file_path="test.py", line=100, body="Comment", finding_id="f1")
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={5: DiffLineInfo(LineType.ADDED, None, 5)},
            )
        }
        assert publisher._resolve_line(comment, diff_mappings) is None

    def test_resolve_line_no_mapping_returns_comment_line(self, publisher: GitHubPublisher) -> None:
        comment = InlineComment(file_path="other.py", line=3, body="Comment", finding_id="f1")
        assert publisher._resolve_line(comment, {}) == 3


class TestGitHubPublisherBuildDiffMappings:
    @pytest.fixture
    def publisher(self) -> GitHubPublisher:
        return GitHubPublisher(comment_client=MagicMock())

    def test_build_mappings_single_file(self, publisher: GitHubPublisher) -> None:
        mr_changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="a.py",
                    new_path="a.py",
                    diff="@@ -1,2 +1,3 @@\n a\n+ b\n c\n",
                )
            ]
        )
        mappings = publisher.build_diff_mappings(mr_changes)
        assert "a.py" in mappings
        assert mappings["a.py"].has_new_line(2)


class TestGitHubPublisherPublishSummary:
    @pytest.mark.asyncio
    async def test_publish_summary_calls_create_issue_comment(
        self,
    ) -> None:
        mock_client = AsyncMock()
        publisher = GitHubPublisher(comment_client=mock_client)
        await publisher.publish_summary(project_id=1, mr_iid=10, summary="Summary text")
        mock_client.create_issue_comment.assert_called_once_with(
            pr_number=10, body="<!-- ai-code-reviewer -->\n\nSummary text"
        )


class TestGitHubPublisherGetExistingSignatures:
    @pytest.mark.asyncio
    async def test_returns_signatures_from_issue_and_review_comments(
        self,
    ) -> None:
        from ai_code_reviewer.schemas.mr import Author, Note

        mock_client = AsyncMock()
        mock_client.list_issue_comments.return_value = [
            Note(
                id=1,
                body="<!-- ai-code-reviewer -->\n<!-- sig:abc123 -->\n\nHi",
                author=Author(id=1, username="bot", name="Bot"),
                created_at=__import__("datetime").datetime.now(),
                system=False,
                noteable_type="MergeRequest",
            )
        ]
        mock_client.list_review_comments.return_value = []

        publisher = GitHubPublisher(comment_client=mock_client)
        sigs = await publisher.get_existing_comment_signatures(project_id=1, mr_iid=10)
        assert "abc123" in sigs

    @pytest.mark.asyncio
    async def test_publish_inline_comment_calls_create_review_comment(
        self,
    ) -> None:
        mock_client = AsyncMock()
        mock_client.list_issue_comments.return_value = []
        mock_client.list_review_comments.return_value = []
        mock_client.create_review_comment = AsyncMock()

        publisher = GitHubPublisher(comment_client=mock_client)
        comment = InlineComment(file_path="f.py", line=1, body="Fix this", finding_id="f1")
        diff_refs = {"head_sha": "sha1"}
        mr_changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="f.py",
                    new_path="f.py",
                    diff="@@ -0,0 +1,1 @@\n+ line\n",
                )
            ]
        )
        published = await publisher.publish_inline_comments(
            project_id=1,
            mr_iid=5,
            comments=[comment],
            diff_refs=diff_refs,
            mr_changes=mr_changes,
        )
        assert published == 1
        mock_client.create_review_comment.assert_called_once()
        call_kw = mock_client.create_review_comment.call_args.kwargs
        assert call_kw["pr_number"] == 5
        assert call_kw["path"] == "f.py"
        assert call_kw["line"] == 1
        assert "sig:" in call_kw["body"]


class TestGitHubPublisherEmptyComments:
    @pytest.mark.asyncio
    async def test_publish_empty_comments_returns_zero(self) -> None:
        mock_client = AsyncMock()
        publisher = GitHubPublisher(comment_client=mock_client)
        result = await publisher.publish_inline_comments(
            project_id=1, mr_iid=5, comments=[], diff_refs={"head_sha": "sha1"}
        )
        assert result == 0
        mock_client.create_review_comment.assert_not_called()


class TestGitHubPublisherDuplicateSkipping:
    @pytest.mark.asyncio
    async def test_skips_duplicate_comment(self) -> None:
        mock_client = AsyncMock()
        comment = InlineComment(file_path="f.py", line=1, body="Fix this", finding_id="f1")

        publisher = GitHubPublisher(comment_client=mock_client)
        sig = publisher.generate_comment_signature(comment)

        bot_note = Note(
            id=1,
            body=f"<!-- ai-code-reviewer -->\n<!-- sig:{sig} -->\n\nFix this",
            author=Author(id=1, username="bot", name="Bot"),
            created_at=DT_NOW,
            system=False,
            noteable_type="MergeRequest",
        )
        mock_client.list_issue_comments.return_value = [bot_note]
        mock_client.list_review_comments.return_value = []

        result = await publisher.publish_inline_comments(
            project_id=1,
            mr_iid=5,
            comments=[comment],
            diff_refs={"head_sha": "sha1"},
        )
        assert result == 0
        mock_client.create_review_comment.assert_not_called()


class TestGitHubPublisherLineNotInDiff:
    @pytest.mark.asyncio
    async def test_skips_comment_on_line_not_in_diff(self) -> None:
        mock_client = AsyncMock()
        mock_client.list_issue_comments.return_value = []
        mock_client.list_review_comments.return_value = []

        publisher = GitHubPublisher(comment_client=mock_client)
        comment = InlineComment(file_path="f.py", line=999, body="Fix", finding_id="f1")
        mr_changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="f.py",
                    new_path="f.py",
                    diff="@@ -1,1 +1,1 @@\n- old\n+ new\n",
                )
            ]
        )
        result = await publisher.publish_inline_comments(
            project_id=1,
            mr_iid=5,
            comments=[comment],
            diff_refs={"head_sha": "sha1"},
            mr_changes=mr_changes,
        )
        assert result == 0


class TestGitHubPublisherPublishFailure:
    @pytest.mark.asyncio
    async def test_handles_create_review_comment_exception(self) -> None:
        mock_client = AsyncMock()
        mock_client.list_issue_comments.return_value = []
        mock_client.list_review_comments.return_value = []
        mock_client.create_review_comment.side_effect = RuntimeError("API error")

        publisher = GitHubPublisher(comment_client=mock_client)
        comment = InlineComment(file_path="f.py", line=1, body="Fix", finding_id="f1")
        mr_changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="f.py",
                    new_path="f.py",
                    diff="@@ -0,0 +1,1 @@\n+ line\n",
                )
            ]
        )
        result = await publisher.publish_inline_comments(
            project_id=1,
            mr_iid=5,
            comments=[comment],
            diff_refs={"head_sha": "sha1"},
            mr_changes=mr_changes,
        )
        assert result == 0


class TestGitHubPublisherContextLine:
    def test_resolve_line_context_returns_new_line(self) -> None:
        publisher = GitHubPublisher(comment_client=MagicMock())
        comment = InlineComment(file_path="test.py", line=3, body="C", finding_id="f1")
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={3: DiffLineInfo(LineType.CONTEXT, 3, 3)},
            )
        }
        assert publisher._resolve_line(comment, diff_mappings) == 3

    def test_resolve_line_deleted_returns_none(self) -> None:
        publisher = GitHubPublisher(comment_client=MagicMock())
        comment = InlineComment(file_path="test.py", line=3, body="C", finding_id="f1")
        diff_mappings = {
            "test.py": FileDiffMapping(
                file_path="test.py",
                lines={3: DiffLineInfo(LineType.DELETED, 3, None)},
            )
        }
        assert publisher._resolve_line(comment, diff_mappings) is None


class TestGitHubPublisherGetExistingSignaturesError:
    @pytest.mark.asyncio
    async def test_returns_empty_set_on_exception(self) -> None:
        mock_client = AsyncMock()
        mock_client.list_issue_comments.side_effect = RuntimeError("Network error")

        publisher = GitHubPublisher(comment_client=mock_client)
        sigs = await publisher.get_existing_comment_signatures(project_id=1, mr_iid=5)
        assert sigs == set()

    @pytest.mark.asyncio
    async def test_extracts_from_review_comments(self) -> None:
        mock_client = AsyncMock()
        mock_client.list_issue_comments.return_value = []

        review_note = Note(
            id=2,
            body="<!-- ai-code-reviewer -->\n<!-- sig:def456 -->\n\nFix",
            author=Author(id=1, username="bot", name="Bot"),
            created_at=DT_NOW,
            system=False,
            noteable_type="MergeRequest",
        )
        mock_client.list_review_comments.return_value = [Discussion(id="2", notes=[review_note])]

        publisher = GitHubPublisher(comment_client=mock_client)
        sigs = await publisher.get_existing_comment_signatures(project_id=1, mr_iid=5)
        assert "def456" in sigs

    @pytest.mark.asyncio
    async def test_ignores_notes_without_bot_marker(self) -> None:
        mock_client = AsyncMock()
        mock_client.list_issue_comments.return_value = [
            Note(
                id=1,
                body="Just a regular comment",
                author=Author(id=1, username="user", name="User"),
                created_at=DT_NOW,
                system=False,
                noteable_type="MergeRequest",
            )
        ]
        mock_client.list_review_comments.return_value = []

        publisher = GitHubPublisher(comment_client=mock_client)
        sigs = await publisher.get_existing_comment_signatures(project_id=1, mr_iid=5)
        assert sigs == set()


class TestCreatePublisher:
    def test_creates_publisher_instance(self) -> None:
        mock_client = MagicMock()
        publisher = create_publisher(mock_client, bot_username="my-bot")
        assert isinstance(publisher, GitHubPublisher)
        assert publisher._bot_username == "my-bot"

    def test_creates_publisher_with_defaults(self) -> None:
        mock_client = MagicMock()
        publisher = create_publisher(mock_client)
        assert isinstance(publisher, GitHubPublisher)
        assert publisher._bot_username == "ai-code-reviewer"
