"""Language detection from file paths.

Single responsibility: detect programming language from file paths
using extension and pattern matching.
"""

from pathlib import Path
from typing import ClassVar, Protocol


class LanguageDetector(Protocol):
    """Protocol for language detection.

    Allows custom language detection strategies to be implemented
    without modifying existing code.
    """

    def detect(self, file_path: str) -> str:
        """Detect language from file path.

        Args:
            file_path: Path to the file

        Returns:
            Language identifier string (e.g., "python", "javascript")
        """
        ...


class ExtensionBasedLanguageDetector:
    """Default language detector using file extensions.

    Can be extended by adding new extensions without modifying
    the class implementation, following OCP.
    """

    # Default extension mappings
    DEFAULT_EXTENSIONS: ClassVar[dict[str, str]] = {
        ".py": "python",
        ".pyi": "python",
        ".js": "javascript",
        ".jsx": "javascript",
        ".mjs": "javascript",
        ".cjs": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".sh": "bash",
        ".bash": "bash",
        ".zsh": "bash",
        ".cpp": "cpp",
        ".cxx": "cpp",
        ".cc": "cpp",
        ".c": "cpp",
        ".h": "cpp",
        ".hpp": "cpp",
        ".rs": "rust",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".json": "json",
        ".md": "markdown",
        ".go": "go",
        ".java": "java",
        ".rb": "ruby",
        ".php": "php",
        ".kt": "kotlin",
        ".swift": "swift",
        ".scala": "scala",
        ".cs": "csharp",
        ".fs": "fsharp",
        ".r": "r",
        ".sql": "sql",
        ".html": "html",
        ".css": "css",
        ".scss": "scss",
        ".less": "less",
        ".vue": "vue",
        ".svelte": "svelte",
    }

    # Special file patterns (checked before extension)
    DEFAULT_PATTERNS: ClassVar[dict[str, str]] = {
        ".gitlab-ci.yml": "ci_config",
        ".gitlab-ci.yaml": "ci_config",
        "Jenkinsfile": "ci_config",
        "Dockerfile": "dockerfile",
        "docker-compose.yml": "docker_compose",
        "docker-compose.yaml": "docker_compose",
        "Makefile": "makefile",
        "CMakeLists.txt": "cmake",
    }

    def __init__(
        self,
        extensions: dict[str, str] | None = None,
        patterns: dict[str, str] | None = None,
    ) -> None:
        """Initialize language detector.

        Args:
            extensions: Extension to language mappings (merged with defaults)
            patterns: Special file patterns (merged with defaults)
        """
        self._extensions = {**self.DEFAULT_EXTENSIONS, **(extensions or {})}
        self._patterns = {**self.DEFAULT_PATTERNS, **(patterns or {})}

    def add_extension(self, extension: str, language: str) -> None:
        """Add or override an extension mapping.

        Extends the detector without modifying its implementation.

        Args:
            extension: File extension (e.g., ".py")
            language: Language identifier (e.g., "python")
        """
        self._extensions[extension] = language

    def add_pattern(self, pattern: str, language: str) -> None:
        """Add or override a file pattern mapping.

        Args:
            pattern: File name pattern (e.g., "Dockerfile")
            language: Language identifier
        """
        self._patterns[pattern] = language

    def detect(self, file_path: str) -> str:
        """Detect language from file path.

        Checks special patterns first, then falls back to extension-based detection.

        Args:
            file_path: Path to the file

        Returns:
            Language identifier or "unknown"
        """
        # Check special patterns first
        for pattern, language in self._patterns.items():
            if file_path.endswith(pattern) or pattern in file_path:
                return language

        # Check for GitHub Actions workflows
        if ".github/workflows/" in file_path:
            return "ci_config"

        # Extension-based detection
        path = Path(file_path)
        ext = path.suffix.lower()
        return self._extensions.get(ext, "unknown")


# Default language detector instance
_default_language_detector = ExtensionBasedLanguageDetector()


def detect_language(file_path: str) -> str:
    """Detect language from file path using default detector.

    Convenience function that uses the default ExtensionBasedLanguageDetector.

    Args:
        file_path: Path to the file

    Returns:
        Language identifier string
    """
    return _default_language_detector.detect(file_path)


def get_language_detector() -> ExtensionBasedLanguageDetector:
    """Get the default language detector for customization.

    Returns:
        The default language detector instance
    """
    return _default_language_detector


def create_language_detector(
    extensions: dict[str, str] | None = None,
    patterns: dict[str, str] | None = None,
) -> ExtensionBasedLanguageDetector:
    """Create a new language detector instance.

    Args:
        extensions: Custom extension mappings
        patterns: Custom file pattern mappings

    Returns:
        Configured language detector
    """
    return ExtensionBasedLanguageDetector(extensions=extensions, patterns=patterns)
