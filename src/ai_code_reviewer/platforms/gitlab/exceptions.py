"""GitLab API exceptions."""


class GitLabAPIError(Exception):
    """GitLab API error."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response_body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class GitLabRateLimitError(GitLabAPIError):
    """Rate limit exceeded."""

    def __init__(self, retry_after: int | None = None) -> None:
        super().__init__("GitLab rate limit exceeded", status_code=429)
        self.retry_after = retry_after
