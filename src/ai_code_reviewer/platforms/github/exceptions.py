"""GitHub API exceptions."""


class GitHubAPIError(Exception):
    """GitHub API error."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response_body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class GitHubRateLimitError(GitHubAPIError):
    """Rate limit exceeded."""

    def __init__(self, retry_after: int | None = None) -> None:
        super().__init__("GitHub rate limit exceeded", status_code=429)
        self.retry_after = retry_after
