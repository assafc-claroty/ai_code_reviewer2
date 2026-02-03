"""GitLab platform integration.

This module provides:
- GitLabClient for API interactions
- GitLabPublisher for posting review comments
- GitLabResponseParser for parsing API responses
"""

from ai_code_reviewer.platforms.gitlab.client import GitLabClient
from ai_code_reviewer.platforms.gitlab.exceptions import GitLabAPIError, GitLabRateLimitError
from ai_code_reviewer.platforms.gitlab.parsers import (
    GitLabResponseParser,
    create_parser,
)
from ai_code_reviewer.platforms.gitlab.publisher import (
    GitLabPublisher,
    create_publisher,
)

__all__ = [
    "GitLabAPIError",
    "GitLabClient",
    "GitLabPublisher",
    "GitLabRateLimitError",
    "GitLabResponseParser",
    "create_parser",
    "create_publisher",
]
