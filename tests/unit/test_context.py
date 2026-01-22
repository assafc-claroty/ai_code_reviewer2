"""Tests for context builder."""

from unittest.mock import AsyncMock

import pytest

from ai_code_reviewer.context import (
    ContextBuilder,
    ExtensionBasedLanguageDetector,
    detect_language,
    get_language_detector,
)
from ai_code_reviewer.schemas.context import ContextConfig
from ai_code_reviewer.schemas.mr import Author, ChangedFile, MergeRequest, MRChanges


class TestLanguageDetection:
    """Tests for language detection."""

    @pytest.mark.parametrize(
        "file_path,expected",
        [
            ("main.py", "python"),
            ("app.js", "javascript"),
            ("app.ts", "typescript"),
            ("script.sh", "bash"),
            ("lib.cpp", "cpp"),
            ("lib.rs", "rust"),
            ("config.yaml", "yaml"),
            ("unknown.xyz", "unknown"),
        ],
    )
    def test_detect_language_by_extension(self, file_path: str, expected: str) -> None:
        """Test language detection by file extension."""
        assert detect_language(file_path) == expected

    @pytest.mark.parametrize(
        "file_path",
        [
            ".gitlab-ci.yml",
            ".gitlab-ci.yaml",
            ".github/workflows/ci.yml",
            ".github/workflows/test.yaml",
        ],
    )
    def test_detect_ci_config(self, file_path: str) -> None:
        """Test CI config file detection."""
        assert detect_language(file_path) == "ci_config"

    def test_jenkinsfile_detection(self) -> None:
        """Test Jenkinsfile detection."""
        assert detect_language("Jenkinsfile") == "ci_config"


class TestExtensionBasedLanguageDetector:
    """Tests for ExtensionBasedLanguageDetector."""

    def test_default_extensions(self) -> None:
        """Test default extension mappings exist."""
        detector = ExtensionBasedLanguageDetector()
        assert detector.detect("test.py") == "python"
        assert detector.detect("test.js") == "javascript"

    def test_add_extension(self) -> None:
        """Test adding custom extension."""
        detector = ExtensionBasedLanguageDetector()
        detector.add_extension(".custom", "custom_lang")
        assert detector.detect("file.custom") == "custom_lang"

    def test_add_pattern(self) -> None:
        """Test adding custom pattern."""
        detector = ExtensionBasedLanguageDetector()
        detector.add_pattern("CustomFile", "custom_lang")
        assert detector.detect("path/to/CustomFile") == "custom_lang"

    def test_custom_extensions_via_constructor(self) -> None:
        """Test custom extensions passed to constructor."""
        detector = ExtensionBasedLanguageDetector(extensions={".xyz": "xyz_lang"})
        assert detector.detect("file.xyz") == "xyz_lang"
        # Default extensions should still work
        assert detector.detect("file.py") == "python"

    def test_get_language_detector(self) -> None:
        """Test getting the default language detector."""
        detector = get_language_detector()
        assert isinstance(detector, ExtensionBasedLanguageDetector)


class TestContextBuilder:
    """Tests for ContextBuilder."""

    # Note: Most ContextBuilder tests require mocking the context fetcher
    # These are integration-level tests that would be in tests/integration/

    def test_count_diff_lines(self) -> None:
        """Test counting diff lines."""
        from ai_code_reviewer.utils.diff import count_diff_lines

        diff = """+added line
-removed line
 context line
+another add
"""
        additions, deletions = count_diff_lines(diff)

        assert additions == 2
        assert deletions == 1

    def test_count_diff_lines_empty(self) -> None:
        """Test counting empty diff."""
        from ai_code_reviewer.utils.diff import count_diff_lines

        additions, deletions = count_diff_lines("")

        assert additions == 0
        assert deletions == 0

    def test_custom_language_detector(self) -> None:
        """Test using custom language detector."""
        from unittest.mock import MagicMock

        # Create a custom detector
        custom_detector = ExtensionBasedLanguageDetector()
        custom_detector.add_extension(".myext", "mylang")

        builder = ContextBuilder(
            context_fetcher=MagicMock(),
            language_detector=custom_detector,
        )

        # The builder should use the custom detector
        assert builder._language_detector.detect("file.myext") == "mylang"


class TestContextConfig:
    """Tests for ContextConfig."""

    def test_default_config_values(self) -> None:
        """Test default configuration values."""
        config = ContextConfig()

        assert config.skip_unknown_language is True
        assert config.summarize_threshold_tokens == 50000
        assert config.summarize_large_files is True

    def test_skip_unknown_language_configurable(self) -> None:
        """Test skip_unknown_language can be disabled."""
        config = ContextConfig(skip_unknown_language=False)

        assert config.skip_unknown_language is False

    def test_summarize_threshold_tokens_validation(self) -> None:
        """Test summarize_threshold_tokens minimum validation."""
        config = ContextConfig(summarize_threshold_tokens=10000)
        assert config.summarize_threshold_tokens == 10000

        # Should fail for values below 1000
        with pytest.raises(ValueError):
            ContextConfig(summarize_threshold_tokens=500)


class TestContextBuilderFiltering:
    """Tests for ContextBuilder file filtering."""

    @pytest.fixture
    def mock_fetcher(self) -> AsyncMock:
        """Create a mock context fetcher."""
        fetcher = AsyncMock()
        fetcher.get_file_content.return_value = "file content"
        return fetcher

    @pytest.fixture
    def sample_mr(self) -> MergeRequest:
        """Create a sample merge request."""
        from datetime import UTC, datetime

        return MergeRequest(
            id=1001,
            iid=1,
            project_id=123,
            title="Test MR",
            description="Test description",
            state="opened",
            source_branch="feature",
            target_branch="main",
            sha="abc123",
            author=Author(id=1, username="testuser", name="Test User"),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            web_url="https://gitlab.example.com/project/-/merge_requests/1",
            labels=[],
        )

    @pytest.mark.asyncio
    async def test_skips_unknown_language_files_by_default(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test that files with unknown language are skipped by default."""
        changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="file.py",
                    new_path="file.py",
                    diff="+line",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
                ChangedFile(
                    old_path="crash.dump",
                    new_path="crash.dump",
                    diff="+binary",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
            ]
        )

        builder = ContextBuilder(context_fetcher=mock_fetcher)
        diff_context = await builder._build_diff_context(sample_mr, changes)

        assert len(diff_context.changed_files) == 1
        assert diff_context.changed_files[0].path == "file.py"

    @pytest.mark.asyncio
    async def test_includes_unknown_language_when_disabled(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test that unknown files are included when skip_unknown_language is False."""
        changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="file.py",
                    new_path="file.py",
                    diff="+line",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
                ChangedFile(
                    old_path="crash.dump",
                    new_path="crash.dump",
                    diff="+binary",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
            ]
        )

        config = ContextConfig(skip_unknown_language=False)
        builder = ContextBuilder(context_fetcher=mock_fetcher, config=config)
        diff_context = await builder._build_diff_context(sample_mr, changes)

        assert len(diff_context.changed_files) == 2
        paths = [f.path for f in diff_context.changed_files]
        assert "file.py" in paths
        assert "crash.dump" in paths

    @pytest.mark.asyncio
    async def test_skips_deleted_files(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test that deleted files are always skipped."""
        changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="deleted.py",
                    new_path="deleted.py",
                    diff="-old content",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=True,
                ),
                ChangedFile(
                    old_path="kept.py",
                    new_path="kept.py",
                    diff="+new content",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
            ]
        )

        builder = ContextBuilder(context_fetcher=mock_fetcher)
        diff_context = await builder._build_diff_context(sample_mr, changes)

        assert len(diff_context.changed_files) == 1
        assert diff_context.changed_files[0].path == "kept.py"


class TestContextBuilderRepoContext:
    """Tests for ContextBuilder repo context building."""

    @pytest.fixture
    def mock_fetcher(self) -> AsyncMock:
        """Create a mock context fetcher."""
        return AsyncMock()

    @pytest.fixture
    def sample_mr(self) -> MergeRequest:
        """Create a sample merge request."""
        from datetime import UTC, datetime

        return MergeRequest(
            id=1001,
            iid=1,
            project_id=123,
            title="Test MR",
            description="Test description",
            state="opened",
            source_branch="feature",
            target_branch="main",
            sha="abc123",
            author=Author(id=1, username="testuser", name="Test User"),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            web_url="https://gitlab.example.com/project/-/merge_requests/1",
            labels=[],
        )

    @pytest.mark.asyncio
    async def test_includes_readme_md(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test that README.md is included when available."""
        mock_fetcher.get_file_content.return_value = "# Project README"

        # Disable contributing to focus test on readme only
        config = ContextConfig(include_readme=True, include_contributing=False)
        builder = ContextBuilder(context_fetcher=mock_fetcher, config=config)
        repo_context = await builder._build_repo_context(sample_mr)

        assert repo_context.readme == "# Project README"
        mock_fetcher.get_file_content.assert_called_with(
            project_id=sample_mr.project_id,
            file_path="README.md",
            ref=sample_mr.target_branch,
        )

    @pytest.mark.asyncio
    async def test_falls_back_to_readme_rst(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test fallback from README.md to README.rst."""

        async def mock_get_file(
            project_id: int,  # noqa: ARG001
            file_path: str,
            ref: str,  # noqa: ARG001
        ) -> str:
            if file_path == "README.md":
                raise FileNotFoundError("Not found")
            if file_path == "README.rst":
                return "Project README (RST)"
            raise FileNotFoundError("Not found")

        mock_fetcher.get_file_content.side_effect = mock_get_file

        # Disable contributing to focus test on readme fallback
        config = ContextConfig(include_readme=True, include_contributing=False)
        builder = ContextBuilder(context_fetcher=mock_fetcher, config=config)
        repo_context = await builder._build_repo_context(sample_mr)

        assert repo_context.readme == "Project README (RST)"
        # Should call README.md first, then README.rst
        assert mock_fetcher.get_file_content.call_count == 2

    @pytest.mark.asyncio
    async def test_readme_not_included_when_disabled(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test that README is not fetched when disabled."""
        # Disable both to ensure no calls are made
        config = ContextConfig(include_readme=False, include_contributing=False)
        builder = ContextBuilder(context_fetcher=mock_fetcher, config=config)
        repo_context = await builder._build_repo_context(sample_mr)

        assert repo_context.readme is None
        mock_fetcher.get_file_content.assert_not_called()

    @pytest.mark.asyncio
    async def test_includes_contributing_md(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test that CONTRIBUTING.md is included when available."""
        mock_fetcher.get_file_content.return_value = "# Contributing Guide"

        config = ContextConfig(include_contributing=True, include_readme=False)
        builder = ContextBuilder(context_fetcher=mock_fetcher, config=config)
        repo_context = await builder._build_repo_context(sample_mr)

        assert repo_context.contributing == "# Contributing Guide"

    @pytest.mark.asyncio
    async def test_contributing_not_included_when_disabled(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test that CONTRIBUTING is not fetched when disabled."""
        config = ContextConfig(include_contributing=False, include_readme=False)
        builder = ContextBuilder(context_fetcher=mock_fetcher, config=config)
        repo_context = await builder._build_repo_context(sample_mr)

        assert repo_context.contributing is None
        mock_fetcher.get_file_content.assert_not_called()

    @pytest.mark.asyncio
    async def test_handles_missing_files_gracefully(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test graceful handling when repo files don't exist."""
        mock_fetcher.get_file_content.side_effect = FileNotFoundError("Not found")

        config = ContextConfig(include_readme=True, include_contributing=True)
        builder = ContextBuilder(context_fetcher=mock_fetcher, config=config)
        repo_context = await builder._build_repo_context(sample_mr)

        assert repo_context.readme is None
        assert repo_context.contributing is None


class TestContextBuilderFileContentFallback:
    """Tests for file content fetching with fallback."""

    @pytest.fixture
    def mock_fetcher(self) -> AsyncMock:
        """Create a mock context fetcher."""
        fetcher = AsyncMock()
        return fetcher

    @pytest.fixture
    def sample_mr(self) -> MergeRequest:
        """Create a sample merge request."""
        from datetime import UTC, datetime

        return MergeRequest(
            id=1001,
            iid=1,
            project_id=123,
            title="Test MR",
            description="Test description",
            state="opened",
            source_branch="feature",
            target_branch="main",
            sha="abc123",
            author=Author(id=1, username="testuser", name="Test User"),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
            web_url="https://gitlab.example.com/project/-/merge_requests/1",
            labels=[],
        )

    @pytest.mark.asyncio
    async def test_falls_back_to_diff_when_file_fetch_fails(
        self,
        mock_fetcher: AsyncMock,
        sample_mr: MergeRequest,
    ) -> None:
        """Test fallback to diff content when file fetch fails."""
        mock_fetcher.get_file_content.side_effect = Exception("API error")

        changes = MRChanges(
            changes=[
                ChangedFile(
                    old_path="file.py",
                    new_path="file.py",
                    diff="+added line\n-removed line",
                    new_file=False,
                    renamed_file=False,
                    deleted_file=False,
                ),
            ]
        )

        builder = ContextBuilder(context_fetcher=mock_fetcher)
        diff_context = await builder._build_diff_context(sample_mr, changes)

        assert len(diff_context.changed_files) == 1
        # Content should fall back to the diff
        assert diff_context.changed_files[0].content == "+added line\n-removed line"
