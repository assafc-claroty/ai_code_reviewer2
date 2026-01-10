"""Context building and management.

This module provides:
- ContextBuilder for assembling review context from MRs
- Pluggable language detection with ExtensionBasedLanguageDetector
- Platform-agnostic context fetching via ContextFetcher protocol
"""

from ai_code_reviewer.context.builder import (
    DEFAULT_REPO_FILES,
    ContextBuilder,
    create_context_builder,
)
from ai_code_reviewer.context.language_detector import (
    ExtensionBasedLanguageDetector,
    LanguageDetector,
    create_language_detector,
    detect_language,
    get_language_detector,
)

__all__ = [
    "DEFAULT_REPO_FILES",
    "ContextBuilder",
    "ExtensionBasedLanguageDetector",
    "LanguageDetector",
    "create_context_builder",
    "create_language_detector",
    "detect_language",
    "get_language_detector",
]
