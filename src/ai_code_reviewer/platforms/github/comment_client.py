"""GitHub comment operations client."""

# pylint: disable=missing-function-docstring

from ai_code_reviewer.platforms.github.http_client import GitHubHTTPClient
from ai_code_reviewer.platforms.github.parsers import GitHubResponseParser
from ai_code_reviewer.schemas.mr import Discussion, Note


class GitHubCommentClient:
    """GitHub comment operations."""

    def __init__(
        self,
        http_client: GitHubHTTPClient,
        parser: GitHubResponseParser,
        owner: str,
        repo: str,
    ) -> None:
        self._http = http_client
        self._parser = parser
        self._repo_path = f"/repos/{owner}/{repo}"

    async def create_issue_comment(
        self,
        pr_number: int,
        body: str,
    ) -> Note:
        data = await self._http.request_json(
            "POST",
            f"{self._repo_path}/issues/{pr_number}/comments",
            json={"body": body},
        )
        return self._parser.parse_comment(data)

    async def create_review_comment(
        self,
        pr_number: int,
        body: str,
        commit_id: str,
        path: str,
        line: int,
        side: str = "RIGHT",
    ) -> Discussion:
        payload = {
            "body": body,
            "commit_id": commit_id,
            "path": path,
            "line": line,
            "side": side,
        }
        data = await self._http.request_json(
            "POST",
            f"{self._repo_path}/pulls/{pr_number}/comments",
            json=payload,
        )
        return self._parser.parse_review_thread(data)

    async def list_issue_comments(self, pr_number: int) -> list[Note]:
        data = await self._http.request_json(
            "GET",
            f"{self._repo_path}/issues/{pr_number}/comments",
            params={"per_page": 100},
        )
        items = data if isinstance(data, list) else []
        return [self._parser.parse_comment(d) for d in items if isinstance(d, dict)]

    async def list_review_comments(self, pr_number: int) -> list[Discussion]:
        data = await self._http.request_json(
            "GET",
            f"{self._repo_path}/pulls/{pr_number}/comments",
            params={"per_page": 100},
        )
        items = data if isinstance(data, list) else []
        return [self._parser.parse_review_thread(d) for d in items if isinstance(d, dict)]
