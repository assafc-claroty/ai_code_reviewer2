"""Tests for context builder."""

import pytest

from ai_code_reviewer.context import (
    ContextBuilder,
    ExtensionBasedLanguageDetector,
    detect_language,
    get_language_detector,
)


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
    def test_detect_language_by_extension(
        self, file_path: str, expected: str
    ) -> None:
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
        detector = ExtensionBasedLanguageDetector(
            extensions={".xyz": "xyz_lang"}
        )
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
