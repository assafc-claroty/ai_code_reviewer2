"""File filtering protocols for context building.

Provides extensible file filtering following the Open/Closed Principle.
New filters can be added without modifying existing code.
"""

from typing import Protocol

from ai_code_reviewer.schemas.mr import ChangedFile


class FileFilter(Protocol):
    """Protocol for filtering files during context building.

    Implementations decide whether a file should be included in the
    review context based on various criteria.
    """

    def should_include(self, change: ChangedFile, language: str) -> bool:
        """Check if a file should be included in the context.

        Args:
            change: The changed file from the MR
            language: Detected language for the file

        Returns:
            True if the file should be included, False to skip it
        """
        ...


class DeletedFileFilter:
    """Filter that excludes deleted files."""

    def should_include(  # pylint: disable=missing-function-docstring
        self, change: ChangedFile, _language: str
    ) -> bool:
        return not change.deleted_file


class UnknownLanguageFilter:
    """Filter that excludes files with unknown/unrecognized language."""

    def should_include(  # pylint: disable=missing-function-docstring
        self, _change: ChangedFile, language: str
    ) -> bool:
        return language != "unknown"


class CompositeFileFilter:
    """Combines multiple filters with AND logic.

    A file is included only if ALL filters return True.
    """

    def __init__(self, filters: list[FileFilter]) -> None:
        self._filters = filters

    def should_include(  # pylint: disable=missing-function-docstring
        self, change: ChangedFile, language: str
    ) -> bool:
        return all(f.should_include(change, language) for f in self._filters)


class AcceptAllFilter:
    """Filter that accepts all files (no filtering)."""

    def should_include(  # pylint: disable=missing-function-docstring
        self, _change: ChangedFile, _language: str
    ) -> bool:
        return True


def create_default_filter(
    *,
    skip_deleted: bool = True,
    skip_unknown_language: bool = True,
) -> FileFilter:
    """Create the default file filter based on configuration.

    Args:
        skip_deleted: Whether to skip deleted files
        skip_unknown_language: Whether to skip files with unknown language

    Returns:
        Configured file filter
    """
    filters: list[FileFilter] = []

    if skip_deleted:
        filters.append(DeletedFileFilter())

    if skip_unknown_language:
        filters.append(UnknownLanguageFilter())

    if not filters:
        return AcceptAllFilter()

    if len(filters) == 1:
        return filters[0]

    return CompositeFileFilter(filters)
