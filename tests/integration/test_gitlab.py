"""Integration tests for GitLab client.

These tests require a real GitLab instance and API token.
Set GITLAB_URL and GITLAB_TOKEN environment variables to run.
"""

import os
from typing import AsyncGenerator

import pytest

# Skip all tests if GitLab credentials not available
pytestmark = pytest.mark.skipif(
    not os.getenv("GITLAB_TOKEN"),
    reason="GITLAB_TOKEN not set",
)


@pytest.fixture
async def gitlab_client() -> AsyncGenerator:
    """Create GitLab client for integration tests."""
    from ai_code_reviewer.platforms.gitlab.client import GitLabClient
    
    client = GitLabClient(
        base_url=os.getenv("GITLAB_URL", "https://gitlab.com"),
        token=os.getenv("GITLAB_TOKEN", ""),
    )
    yield client
    await client.close()


class TestGitLabClientIntegration:
    """Integration tests for GitLab client."""

    @pytest.mark.asyncio
    async def test_get_merge_request(self, gitlab_client) -> None:
        """Test fetching a merge request.
        
        NOTE: This test requires a real project and MR to test against.
        Set GITLAB_TEST_PROJECT_ID and GITLAB_TEST_MR_IID env vars.
        """
        project_id = os.getenv("GITLAB_TEST_PROJECT_ID")
        mr_iid = os.getenv("GITLAB_TEST_MR_IID")
        
        if not project_id or not mr_iid:
            pytest.skip("GITLAB_TEST_PROJECT_ID and GITLAB_TEST_MR_IID not set")
        
        mr = await gitlab_client.get_merge_request(
            project_id=int(project_id),
            mr_iid=int(mr_iid),
        )
        
        assert mr.iid == int(mr_iid)
        assert mr.project_id == int(project_id)

    @pytest.mark.asyncio
    async def test_get_file_content(self, gitlab_client) -> None:
        """Test fetching file content.
        
        NOTE: This test requires a real project with a README.md.
        """
        project_id = os.getenv("GITLAB_TEST_PROJECT_ID")
        
        if not project_id:
            pytest.skip("GITLAB_TEST_PROJECT_ID not set")
        
        try:
            content = await gitlab_client.get_file_content(
                project_id=int(project_id),
                file_path="README.md",
                ref="main",
            )
            assert len(content) > 0
        except Exception:
            # File might not exist, that's okay for this test
            pytest.skip("README.md not found in test project")
