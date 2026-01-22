"""Context building and management.

This module provides:
- ContextBuilder for assembling review context from MRs
- ContextUpdater for immutable context mutations
- Pluggable language detection with ExtensionBasedLanguageDetector
- Platform-agnostic context fetching via ContextFetcher protocol
- Extensible file filtering via FileFilter protocol
"""

from ai_code_reviewer.context.builder import (
    DEFAULT_REPO_FILES,
    ContextBuilder,
    create_context_builder,
)
from ai_code_reviewer.context.caching import (
    CachingContextFetcher,
    create_caching_context_fetcher,
)
from ai_code_reviewer.context.filters import (
    AcceptAllFilter,
    CompositeFileFilter,
    DeletedFileFilter,
    FileFilter,
    UnknownLanguageFilter,
    create_default_filter,
)
from ai_code_reviewer.context.language_detector import (
    ExtensionBasedLanguageDetector,
    LanguageDetector,
    create_language_detector,
    detect_language,
    get_language_detector,
)
from ai_code_reviewer.context.updater import (
    ContextUpdater,
    create_context_updater,
)

__all__ = [
    "DEFAULT_REPO_FILES",
    "AcceptAllFilter",
    "CachingContextFetcher",
    "CompositeFileFilter",
    "ContextBuilder",
    "ContextUpdater",
    "DeletedFileFilter",
    "ExtensionBasedLanguageDetector",
    "FileFilter",
    "LanguageDetector",
    "UnknownLanguageFilter",
    "create_caching_context_fetcher",
    "create_context_builder",
    "create_context_updater",
    "create_default_filter",
    "create_language_detector",
    "detect_language",
    "get_language_detector",
]
