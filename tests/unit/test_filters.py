"""Tests for file filtering."""

import pytest

from ai_code_reviewer.context.filters import (
    AcceptAllFilter,
    CompositeFileFilter,
    DeletedFileFilter,
    UnknownLanguageFilter,
    create_default_filter,
)
from ai_code_reviewer.schemas.mr import ChangedFile


@pytest.fixture
def sample_python_file() -> ChangedFile:
    """Create a sample Python file change."""
    return ChangedFile(
        old_path="file.py",
        new_path="file.py",
        diff="+new line",
        new_file=False,
        renamed_file=False,
        deleted_file=False,
    )


@pytest.fixture
def sample_deleted_file() -> ChangedFile:
    """Create a sample deleted file change."""
    return ChangedFile(
        old_path="deleted.py",
        new_path="deleted.py",
        diff="-removed",
        new_file=False,
        renamed_file=False,
        deleted_file=True,
    )


@pytest.fixture
def sample_unknown_file() -> ChangedFile:
    """Create a sample file with unknown extension."""
    return ChangedFile(
        old_path="file.xyz",
        new_path="file.xyz",
        diff="+data",
        new_file=False,
        renamed_file=False,
        deleted_file=False,
    )


class TestDeletedFileFilter:
    """Tests for DeletedFileFilter."""

    def test_excludes_deleted_files(self, sample_deleted_file: ChangedFile) -> None:
        """Test that deleted files are excluded."""
        filter_ = DeletedFileFilter()
        assert filter_.should_include(sample_deleted_file, "python") is False

    def test_includes_non_deleted_files(self, sample_python_file: ChangedFile) -> None:
        """Test that non-deleted files are included."""
        filter_ = DeletedFileFilter()
        assert filter_.should_include(sample_python_file, "python") is True


class TestUnknownLanguageFilter:
    """Tests for UnknownLanguageFilter."""

    def test_excludes_unknown_language(self, sample_unknown_file: ChangedFile) -> None:
        """Test that files with unknown language are excluded."""
        filter_ = UnknownLanguageFilter()
        assert filter_.should_include(sample_unknown_file, "unknown") is False

    def test_includes_known_language(self, sample_python_file: ChangedFile) -> None:
        """Test that files with known language are included."""
        filter_ = UnknownLanguageFilter()
        assert filter_.should_include(sample_python_file, "python") is True

    def test_includes_any_non_unknown_language(self, sample_python_file: ChangedFile) -> None:
        """Test that any non-'unknown' language is included."""
        filter_ = UnknownLanguageFilter()
        for lang in ["javascript", "rust", "go", "cpp", "bash"]:
            assert filter_.should_include(sample_python_file, lang) is True


class TestAcceptAllFilter:
    """Tests for AcceptAllFilter."""

    def test_accepts_all_files(
        self,
        sample_python_file: ChangedFile,
        sample_deleted_file: ChangedFile,
        sample_unknown_file: ChangedFile,
    ) -> None:
        """Test that AcceptAllFilter accepts everything."""
        filter_ = AcceptAllFilter()
        assert filter_.should_include(sample_python_file, "python") is True
        assert filter_.should_include(sample_deleted_file, "python") is True
        assert filter_.should_include(sample_unknown_file, "unknown") is True


class TestCompositeFileFilter:
    """Tests for CompositeFileFilter."""

    def test_all_filters_must_pass(self, sample_python_file: ChangedFile) -> None:
        """Test that all filters must return True for inclusion."""
        # Both filters pass
        filter_ = CompositeFileFilter([DeletedFileFilter(), UnknownLanguageFilter()])
        assert filter_.should_include(sample_python_file, "python") is True

    def test_fails_if_any_filter_fails(self, sample_deleted_file: ChangedFile) -> None:
        """Test that file is excluded if any filter fails."""
        filter_ = CompositeFileFilter([DeletedFileFilter(), UnknownLanguageFilter()])
        # DeletedFileFilter will fail for deleted file
        assert filter_.should_include(sample_deleted_file, "python") is False

    def test_empty_composite_accepts_all(self, sample_python_file: ChangedFile) -> None:
        """Test that empty composite filter accepts all files."""
        filter_ = CompositeFileFilter([])
        assert filter_.should_include(sample_python_file, "python") is True


class TestCreateDefaultFilter:
    """Tests for create_default_filter factory function."""

    def test_default_filter_skips_deleted_and_unknown(
        self,
        sample_python_file: ChangedFile,
        sample_deleted_file: ChangedFile,
        sample_unknown_file: ChangedFile,
    ) -> None:
        """Test default filter configuration."""
        filter_ = create_default_filter()

        # Should include Python file
        assert filter_.should_include(sample_python_file, "python") is True

        # Should exclude deleted file
        assert filter_.should_include(sample_deleted_file, "python") is False

        # Should exclude unknown language
        assert filter_.should_include(sample_unknown_file, "unknown") is False

    def test_filter_with_skip_deleted_disabled(self, sample_deleted_file: ChangedFile) -> None:
        """Test filter with skip_deleted disabled."""
        filter_ = create_default_filter(skip_deleted=False)

        # Should now include deleted files (but still exclude unknown)
        assert filter_.should_include(sample_deleted_file, "python") is True

    def test_filter_with_skip_unknown_disabled(self, sample_unknown_file: ChangedFile) -> None:
        """Test filter with skip_unknown_language disabled."""
        filter_ = create_default_filter(skip_unknown_language=False)

        # Should now include unknown language files (but still exclude deleted)
        assert filter_.should_include(sample_unknown_file, "unknown") is True

    def test_filter_with_both_disabled_returns_accept_all(
        self,
        sample_python_file: ChangedFile,
        sample_deleted_file: ChangedFile,
        sample_unknown_file: ChangedFile,
    ) -> None:
        """Test filter with both options disabled returns AcceptAllFilter."""
        filter_ = create_default_filter(skip_deleted=False, skip_unknown_language=False)

        # All files should be accepted
        assert filter_.should_include(sample_python_file, "python") is True
        assert filter_.should_include(sample_deleted_file, "python") is True
        assert filter_.should_include(sample_unknown_file, "unknown") is True

    def test_single_filter_optimization(self) -> None:
        """Test that single filter returns unwrapped filter."""
        filter_ = create_default_filter(skip_deleted=True, skip_unknown_language=False)
        assert isinstance(filter_, DeletedFileFilter)

        filter_ = create_default_filter(skip_deleted=False, skip_unknown_language=True)
        assert isinstance(filter_, UnknownLanguageFilter)
