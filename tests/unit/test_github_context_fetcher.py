"""Tests for GitHub context fetcher."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_code_reviewer.platforms.github.context_fetcher import GitHubContextFetcher
from ai_code_reviewer.schemas.mr import MergeRequest


class TestGitHubContextFetcher:
    @pytest.fixture
    def mock_http(self) -> AsyncMock:
        return AsyncMock()

    @pytest.fixture
    def mock_parser(self) -> MagicMock:
        return MagicMock()

    @pytest.fixture
    def fetcher(
        self,
        mock_http: AsyncMock,
        mock_parser: MagicMock,
    ) -> GitHubContextFetcher:
        return GitHubContextFetcher(
            mock_http,
            mock_parser,
            owner="org",
            repo="repo",
        )

    @pytest.mark.asyncio
    async def test_get_merge_request(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
        mock_parser: MagicMock,
    ) -> None:
        pr_data = {"id": 1, "number": 2, "title": "PR", "state": "open"}
        mock_http.request_json.return_value = pr_data
        mr = MagicMock(spec=MergeRequest)
        mock_parser.parse_pull_request.return_value = mr

        result = await fetcher.get_merge_request(project_id=100, mr_iid=2)

        assert result == mr
        mock_http.request_json.assert_called_once()
        call_args = mock_http.request_json.call_args
        assert "/repos/org/repo/pulls/2" in call_args[0][1]
        mock_parser.parse_pull_request.assert_called_once_with(pr_data, 100)

    @pytest.mark.asyncio
    async def test_get_merge_request_changes(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = [
            {
                "filename": "a.py",
                "previous_filename": "a.py",
                "status": "modified",
                "patch": "@@ -1 +1 @@\n+ x\n",
            }
        ]

        result = await fetcher.get_merge_request_changes(project_id=100, mr_iid=3)

        assert len(result.changes) == 1
        assert result.changes[0].new_path == "a.py"
        assert result.changes[0].diff == "@@ -1 +1 @@\n+ x\n"
        mock_http.request_json.assert_called_once()
        assert "/pulls/3/files" in mock_http.request_json.call_args[0][1]

    @pytest.mark.asyncio
    async def test_get_file_content(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        import base64

        content = "print('hello')"
        mock_http.request_json.return_value = {
            "content": base64.b64encode(content.encode()).decode(),
            "encoding": "base64",
        }

        result = await fetcher.get_file_content(
            project_id=100,
            file_path="src/main.py",
            ref="main",
        )

        assert result == content
        mock_http.request_json.assert_called_once()
        call_kw = mock_http.request_json.call_args.kwargs
        assert call_kw.get("params", {}).get("ref") == "main"

    @pytest.mark.asyncio
    async def test_get_repository_tree(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.side_effect = [
            {"commit": {"tree": {"sha": "treesha123"}}},
            {"tree": [{"path": "src", "type": "tree", "sha": "x"}]},
        ]

        result = await fetcher.get_repository_tree(
            project_id=100, ref="main", path="", recursive=False
        )

        assert len(result) == 1
        assert result[0]["path"] == "src"
        assert mock_http.request_json.call_count == 2

    @pytest.mark.asyncio
    async def test_get_repository_tree_with_path_filter(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.side_effect = [
            {"commit": {"tree": {"sha": "treesha123"}}},
            {
                "tree": [
                    {"path": "src", "type": "tree", "sha": "x"},
                    {"path": "src/main.py", "type": "blob", "sha": "y"},
                    {"path": "docs", "type": "tree", "sha": "z"},
                ]
            },
        ]

        result = await fetcher.get_repository_tree(
            project_id=100, ref="main", path="src", recursive=True
        )

        assert len(result) == 2
        paths = [t["path"] for t in result]
        assert "src" in paths
        assert "src/main.py" in paths
        assert "docs" not in paths

    @pytest.mark.asyncio
    async def test_get_repository_tree_invalid_commit_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = "not a dict"

        result = await fetcher.get_repository_tree(project_id=100, ref="main")

        assert result == []

    @pytest.mark.asyncio
    async def test_get_repository_tree_missing_tree_sha_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = {"commit": {"tree": {}}}

        result = await fetcher.get_repository_tree(project_id=100, ref="main")

        assert result == []

    @pytest.mark.asyncio
    async def test_get_file_content_non_dict_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = "not a dict"

        result = await fetcher.get_file_content(project_id=100, file_path="test.py", ref="main")

        assert result == ""

    @pytest.mark.asyncio
    async def test_get_file_content_non_base64_encoding_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = {
            "content": "some content",
            "encoding": "utf-8",
        }

        result = await fetcher.get_file_content(project_id=100, file_path="test.py", ref="main")

        assert result == ""

    @pytest.mark.asyncio
    async def test_get_file_content_invalid_base64_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = {
            "content": "!!!invalid-base64!!!",
            "encoding": "base64",
        }

        result = await fetcher.get_file_content(project_id=100, file_path="test.py", ref="main")

        assert result == ""

    @pytest.mark.asyncio
    async def test_get_merge_request_changes_non_list_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = {"error": "not a list"}

        result = await fetcher.get_merge_request_changes(project_id=100, mr_iid=3)

        assert result.changes == []

    @pytest.mark.asyncio
    async def test_get_merge_request_changes_added_file(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = [
            {
                "filename": "new_file.py",
                "status": "added",
                "patch": "@@ -0,0 +1 @@\n+x\n",
            }
        ]

        result = await fetcher.get_merge_request_changes(project_id=100, mr_iid=3)

        assert len(result.changes) == 1
        assert result.changes[0].new_file is True
        assert result.changes[0].deleted_file is False

    @pytest.mark.asyncio
    async def test_get_merge_request_changes_renamed_file(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = [
            {
                "filename": "new_name.py",
                "previous_filename": "old_name.py",
                "status": "renamed",
                "patch": "",
            }
        ]

        result = await fetcher.get_merge_request_changes(project_id=100, mr_iid=3)

        assert len(result.changes) == 1
        assert result.changes[0].renamed_file is True
        assert result.changes[0].old_path == "old_name.py"
        assert result.changes[0].new_path == "new_name.py"

    @pytest.mark.asyncio
    async def test_resolve_tree_sha_commit_not_dict_returns_none(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = {"commit": "not-a-dict"}

        result = await fetcher.get_repository_tree(project_id=100, ref="main")

        assert result == []

    @pytest.mark.asyncio
    async def test_resolve_tree_sha_tree_not_dict_returns_none(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.return_value = {"commit": {"tree": "not-a-dict"}}

        result = await fetcher.get_repository_tree(project_id=100, ref="main")

        assert result == []

    @pytest.mark.asyncio
    async def test_fetch_tree_entries_non_dict_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.side_effect = [
            {"commit": {"tree": {"sha": "treesha"}}},
            "not a dict",
        ]

        result = await fetcher.get_repository_tree(project_id=100, ref="main")

        assert result == []

    @pytest.mark.asyncio
    async def test_fetch_tree_entries_non_list_tree_returns_empty(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        mock_http.request_json.side_effect = [
            {"commit": {"tree": {"sha": "treesha"}}},
            {"tree": "not-a-list"},
        ]

        result = await fetcher.get_repository_tree(project_id=100, ref="main")

        assert result == []

    @pytest.mark.asyncio
    async def test_close_delegates_to_http(
        self,
        fetcher: GitHubContextFetcher,
        mock_http: AsyncMock,
    ) -> None:
        await fetcher.close()
        mock_http.close.assert_called_once()
