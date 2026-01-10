"""Pytest configuration and shared fixtures."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

import pytest
from pydantic import SecretStr

from ai_code_reviewer.config import Settings
from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    ContextConfig,
    DiffContext,
    FileContext,
    MRMetadataContext,
    RelatedContext,
    RepoContext,
)
from ai_code_reviewer.schemas.mr import (
    Author,
    ChangedFile,
    DiffRefs,
    MergeRequest,
    MRChanges,
    ReviewRequest,
)
from ai_code_reviewer.schemas.prompts import AssembledPrompt, PromptConfig, PromptParameters
from ai_code_reviewer.schemas.review import (
    Category,
    FileFinding,
    ReviewResult,
    ReviewRun,
    ReviewRunStatus,
    ReviewSummary,
    ReviewTrigger,
    Severity,
)


@pytest.fixture
def test_settings() -> Settings:
    """Create test settings with mock values."""
    return Settings(
        app_env="development",
        debug=True,
        gitlab_token=SecretStr("test-token"),
        gemini_api_key=SecretStr("test-api-key"),
        database_url="postgresql+asyncpg://test:test@localhost:5432/test_db",
        redis_url="redis://localhost:6379/1",
        prompts_dir=Path("tests/fixtures/prompts"),
    )


@pytest.fixture
def sample_author() -> Author:
    """Create a sample MR author."""
    return Author(
        id=1,
        username="testuser",
        name="Test User",
        email="test@example.com",
    )


@pytest.fixture
def sample_diff_refs() -> DiffRefs:
    """Create sample diff refs."""
    return DiffRefs(
        base_sha="a" * 40,
        head_sha="b" * 40,
        start_sha="c" * 40,
    )


@pytest.fixture
def sample_merge_request(sample_author: Author, sample_diff_refs: DiffRefs) -> MergeRequest:
    """Create a sample merge request."""
    now = datetime.now(timezone.utc)
    return MergeRequest(
        id=12345,
        iid=123,
        project_id=456,
        title="Add user authentication",
        description="Implements JWT-based authentication",
        state="opened",
        source_branch="feature/auth",
        target_branch="main",
        author=sample_author,
        created_at=now,
        updated_at=now,
        web_url="https://gitlab.com/org/repo/-/merge_requests/123",
        sha="b" * 40,
        diff_refs=sample_diff_refs,
        labels=["feature", "backend"],
        draft=False,
    )


@pytest.fixture
def sample_changed_file() -> ChangedFile:
    """Create a sample changed file."""
    return ChangedFile(
        old_path="backend/auth/service.py",
        new_path="backend/auth/service.py",
        new_file=False,
        renamed_file=False,
        deleted_file=False,
        diff="""@@ -1,5 +1,15 @@
+from typing import Optional
+from pydantic import BaseModel
+
+class User(BaseModel):
+    id: int
+    email: str
+
+async def authenticate_user(email: str, password: str) -> Optional[User]:
+    user = await db.get_user_by_email(email)
+    if not user:
+        raise AuthError("User not found")
+    return user
""",
    )


@pytest.fixture
def sample_mr_changes(sample_changed_file: ChangedFile) -> MRChanges:
    """Create sample MR changes."""
    return MRChanges(changes=[sample_changed_file])


@pytest.fixture
def sample_review_request() -> ReviewRequest:
    """Create a sample review request."""
    return ReviewRequest(
        platform="gitlab",
        project_id=456,
        mr_iid=123,
        project_path="org/repo",
        action="open",
        sha="b" * 40,
        source_branch="feature/auth",
        target_branch="main",
        title="Add user authentication",
        author_username="testuser",
        force=False,
    )


@pytest.fixture
def sample_file_finding() -> FileFinding:
    """Create a sample file finding."""
    return FileFinding(
        file_path="backend/auth/service.py",
        line_start=10,
        line_end=12,
        severity=Severity.MEDIUM,
        category=Category.SECURITY,
        message="Password comparison should use constant-time comparison",
        suggestion="Use secrets.compare_digest() instead of == for password comparison",
        is_blocking=False,
    )


@pytest.fixture
def sample_review_summary() -> ReviewSummary:
    """Create a sample review summary."""
    return ReviewSummary(
        executive_summary="This MR adds user authentication with some security considerations.",
        risk_level=Severity.MEDIUM,
        can_merge=True,
        blocking_issues_count=0,
        total_findings_count=3,
        recommendations=["Add rate limiting", "Consider using bcrypt"],
    )


@pytest.fixture
def sample_review_result(
    sample_review_summary: ReviewSummary,
    sample_file_finding: FileFinding,
) -> ReviewResult:
    """Create a sample review result."""
    return ReviewResult(
        run_id="run_test_123",
        mr_iid=123,
        project_id=456,
        created_at=datetime.now(timezone.utc),
        summary=sample_review_summary,
        file_findings=[sample_file_finding],
        cross_file_issues=[],
        inline_comments=[],
    )


@pytest.fixture
def sample_review_run(sample_review_result: ReviewResult) -> ReviewRun:
    """Create a sample review run."""
    now = datetime.now(timezone.utc)
    return ReviewRun(
        run_id="run_test_123",
        mr_iid=123,
        project_id=456,
        mr_sha="b" * 40,
        trigger=ReviewTrigger.WEBHOOK,
        status=ReviewRunStatus.COMPLETED,
        created_at=now,
        completed_at=now,
        prompt_versions={"global_base": "1.0", "lang_python": "1.0"},
        result=sample_review_result,
    )


@pytest.fixture
def sample_context_config() -> ContextConfig:
    """Create a sample context configuration."""
    return ContextConfig(
        max_tokens=100000,
        max_related_files=20,
        include_readme=True,
        include_contributing=True,
        include_style_guides=True,
    )


@pytest.fixture
def sample_file_context() -> FileContext:
    """Create a sample file context."""
    return FileContext(
        path="backend/auth/service.py",
        content="async def authenticate_user(email: str, password: str) -> User:\n    ...",
        language="python",
        is_summarized=False,
        token_count=150,
    )


@pytest.fixture
def sample_context_artifact(sample_file_context: FileContext) -> ContextArtifact:
    """Create a sample context artifact."""
    return ContextArtifact(
        artifact_id="ctx_test_123",
        run_id="run_test_123",
        created_at=datetime.now(timezone.utc),
        mr_metadata=MRMetadataContext(
            title="Add user authentication",
            description="Implements JWT-based authentication",
            author="testuser",
            source_branch="feature/auth",
            target_branch="main",
            labels=["feature", "backend"],
        ),
        diff_context=DiffContext(
            changed_files=[sample_file_context],
            total_additions=50,
            total_deletions=10,
            total_files=1,
        ),
        repo_context=RepoContext(
            readme="# My Project\n\nA sample project.",
            contributing=None,
            style_guides=[],
            architecture_docs=[],
        ),
        related_context=RelatedContext(
            imports=[],
            tests=[],
            interfaces=[],
            models=[],
        ),
        total_tokens=5000,
        summarization_applied=False,
    )


@pytest.fixture
def sample_prompt_config() -> PromptConfig:
    """Create a sample prompt configuration."""
    return PromptConfig(
        version="1.0",
        id="test_prompt",
        type="base",
        system_prompt="You are a code reviewer.",
        parameters=PromptParameters(
            temperature=0.1,
            max_output_tokens=4096,
        ),
    )


@pytest.fixture
def sample_assembled_prompt() -> AssembledPrompt:
    """Create a sample assembled prompt."""
    return AssembledPrompt(
        system_prompt="You are a senior staff engineer performing code review...",
        user_prompt="## Merge Request\n\nTitle: Add user authentication\n\n## Diff\n...",
        parameters=PromptParameters(temperature=0.1, max_output_tokens=8192),
        prompt_versions={"global_base": "1.0"},
        output_schema=None,
    )


@pytest.fixture
def mock_gitlab_client() -> AsyncMock:
    """Create a mock GitLab client."""
    client = AsyncMock()
    client.get_merge_request = AsyncMock()
    client.get_merge_request_changes = AsyncMock()
    client.get_file_content = AsyncMock()
    client.create_mr_note = AsyncMock()
    client.create_mr_discussion = AsyncMock()
    client.list_mr_discussions = AsyncMock(return_value=[])
    return client


@pytest.fixture
def mock_model_client() -> AsyncMock:
    """Create a mock model client."""
    client = AsyncMock()
    client.generate = AsyncMock()
    return client


@pytest.fixture
def temp_prompts_dir(tmp_path: Path) -> Path:
    """Create a temporary prompts directory with test prompts."""
    prompts_dir = tmp_path / "prompts"
    
    # Create directory structure
    (prompts_dir / "global").mkdir(parents=True)
    (prompts_dir / "languages").mkdir(parents=True)
    (prompts_dir / "projects").mkdir(parents=True)
    
    # Create base prompt
    base_prompt = """
version: "1.0"
id: global_base
type: base

system_prompt: |
  You are a senior staff engineer performing code review.
  Be constructive and specific.

parameters:
  temperature: 0.1
  max_output_tokens: 8192

defaults:
  tone: professional
  strictness: balanced
  focus_areas:
    - correctness
    - security
"""
    (prompts_dir / "global" / "base.yaml").write_text(base_prompt)
    
    # Create Python language prompt
    python_prompt = """
version: "1.0"
id: lang_python
type: language
language: python
extends: global_base

context_injection: |
  ## Python-Specific Review Checklist
  - All functions must have type hints
  - No bare except clauses
  - Use structured logging

checks:
  - id: no_bare_except
    pattern: "except:"
    severity: high
    message: "Bare except catches SystemExit"
"""
    (prompts_dir / "languages" / "python.yaml").write_text(python_prompt)
    
    # Create synthesis prompt
    synthesis_prompt = """
version: "1.0"
id: global_synthesis
type: synthesis

system_prompt: |
  You are synthesizing code review findings across multiple files.
  Identify cross-file issues, patterns, and provide an overall assessment.

parameters:
  temperature: 0.1
  max_output_tokens: 4096
"""
    (prompts_dir / "global" / "synthesis.yaml").write_text(synthesis_prompt)
    
    return prompts_dir


# Async test utilities
@pytest.fixture
def anyio_backend() -> str:
    """Use asyncio for async tests."""
    return "asyncio"
