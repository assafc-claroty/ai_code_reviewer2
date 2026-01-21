"""Tests for diff parsing utilities."""

import pytest

from ai_code_reviewer.utils.diff import (
    DiffLineInfo,
    FileDiffMapping,
    LineType,
    count_diff_lines,
    extract_hunks,
    is_binary_diff,
    parse_diff_mapping,
)


class TestParseDiffMapping:
    """Tests for parse_diff_mapping function."""

    def test_simple_addition(self) -> None:
        """Test parsing a simple diff with only additions."""
        diff = """@@ -0,0 +1,3 @@
+line 1
+line 2
+line 3
"""
        mapping = parse_diff_mapping(diff, "test.py")

        assert mapping.file_path == "test.py"
        assert len(mapping.lines) == 3

        assert mapping.lines[1] == DiffLineInfo(LineType.ADDED, None, 1)
        assert mapping.lines[2] == DiffLineInfo(LineType.ADDED, None, 2)
        assert mapping.lines[3] == DiffLineInfo(LineType.ADDED, None, 3)

    def test_mixed_additions_and_context(self) -> None:
        """Test parsing diff with additions and context lines."""
        diff = """@@ -1,3 +1,4 @@
 existing line 1
+new line
 existing line 2
 existing line 3
"""
        mapping = parse_diff_mapping(diff, "test.py")

        assert mapping.lines[1] == DiffLineInfo(LineType.CONTEXT, 1, 1)
        assert mapping.lines[2] == DiffLineInfo(LineType.ADDED, None, 2)
        assert mapping.lines[3] == DiffLineInfo(LineType.CONTEXT, 2, 3)
        assert mapping.lines[4] == DiffLineInfo(LineType.CONTEXT, 3, 4)

    def test_deletion_only(self) -> None:
        """Test parsing diff with only deletions (no new lines to comment on)."""
        diff = """@@ -1,2 +1,1 @@
-removed line
 kept line
"""
        mapping = parse_diff_mapping(diff, "test.py")

        assert len(mapping.lines) == 1
        assert mapping.lines[1] == DiffLineInfo(LineType.CONTEXT, 2, 1)

    def test_multiple_hunks(self) -> None:
        """Test parsing diff with multiple hunks."""
        diff = """@@ -1,3 +1,3 @@
 line 1
-old line 2
+new line 2
 line 3
@@ -10,3 +10,4 @@
 line 10
+new line 11
 line 11
 line 12
"""
        mapping = parse_diff_mapping(diff, "test.py")

        # First hunk
        assert mapping.lines[1] == DiffLineInfo(LineType.CONTEXT, 1, 1)
        assert mapping.lines[2] == DiffLineInfo(LineType.ADDED, None, 2)
        assert mapping.lines[3] == DiffLineInfo(LineType.CONTEXT, 3, 3)

        # Second hunk
        assert mapping.lines[10] == DiffLineInfo(LineType.CONTEXT, 10, 10)
        assert mapping.lines[11] == DiffLineInfo(LineType.ADDED, None, 11)
        assert mapping.lines[12] == DiffLineInfo(LineType.CONTEXT, 11, 12)
        assert mapping.lines[13] == DiffLineInfo(LineType.CONTEXT, 12, 13)

    def test_empty_diff(self) -> None:
        """Test parsing empty diff."""
        mapping = parse_diff_mapping("", "test.py")

        assert mapping.file_path == "test.py"
        assert len(mapping.lines) == 0

    def test_diff_with_file_headers(self) -> None:
        """Test parsing diff with --- and +++ headers."""
        diff = """--- a/test.py
+++ b/test.py
@@ -1,2 +1,3 @@
 line 1
+new line
 line 2
"""
        mapping = parse_diff_mapping(diff, "test.py")

        assert mapping.lines[1] == DiffLineInfo(LineType.CONTEXT, 1, 1)
        assert mapping.lines[2] == DiffLineInfo(LineType.ADDED, None, 2)
        assert mapping.lines[3] == DiffLineInfo(LineType.CONTEXT, 2, 3)

    def test_diff_with_no_newline_marker(self) -> None:
        """Test parsing diff with 'No newline at end of file' marker."""
        diff = r"""@@ -1,2 +1,2 @@
 line 1
-old line 2
\ No newline at end of file
+new line 2
\ No newline at end of file
"""
        mapping = parse_diff_mapping(diff, "test.py")

        assert mapping.lines[1] == DiffLineInfo(LineType.CONTEXT, 1, 1)
        assert mapping.lines[2] == DiffLineInfo(LineType.ADDED, None, 2)


class TestFileDiffMapping:
    """Tests for FileDiffMapping class."""

    def test_get_position_existing(self) -> None:
        """Test getting position for existing line."""
        mapping = FileDiffMapping(
            file_path="test.py",
            lines={
                1: DiffLineInfo(LineType.ADDED, None, 1),
                2: DiffLineInfo(LineType.CONTEXT, 1, 2),
            },
        )

        result = mapping.get_position(1)
        assert result == DiffLineInfo(LineType.ADDED, None, 1)

        result = mapping.get_position(2)
        assert result == DiffLineInfo(LineType.CONTEXT, 1, 2)

    def test_get_position_not_in_diff(self) -> None:
        """Test getting position for line not in diff."""
        mapping = FileDiffMapping(
            file_path="test.py",
            lines={1: DiffLineInfo(LineType.ADDED, None, 1)},
        )

        result = mapping.get_position(100)
        assert result is None

    def test_has_new_line(self) -> None:
        """Test checking if line is in diff."""
        mapping = FileDiffMapping(
            file_path="test.py",
            lines={
                1: DiffLineInfo(LineType.ADDED, None, 1),
                2: DiffLineInfo(LineType.CONTEXT, 1, 2),
            },
        )

        assert mapping.has_new_line(1) is True
        assert mapping.has_new_line(2) is True
        assert mapping.has_new_line(100) is False


class TestLineType:
    """Tests for LineType enum."""

    def test_line_type_values(self) -> None:
        """Test LineType enum values."""
        assert LineType.ADDED.value == "added"
        assert LineType.DELETED.value == "deleted"
        assert LineType.CONTEXT.value == "context"


class TestDiffLineInfo:
    """Tests for DiffLineInfo dataclass."""

    def test_added_line(self) -> None:
        """Test creating an added line info."""
        info = DiffLineInfo(LineType.ADDED, None, 5)
        assert info.line_type == LineType.ADDED
        assert info.old_line is None
        assert info.new_line == 5

    def test_context_line(self) -> None:
        """Test creating a context line info."""
        info = DiffLineInfo(LineType.CONTEXT, 10, 12)
        assert info.line_type == LineType.CONTEXT
        assert info.old_line == 10
        assert info.new_line == 12

    def test_deleted_line(self) -> None:
        """Test creating a deleted line info."""
        info = DiffLineInfo(LineType.DELETED, 5, None)
        assert info.line_type == LineType.DELETED
        assert info.old_line == 5
        assert info.new_line is None

    def test_frozen(self) -> None:
        """Test that DiffLineInfo is immutable."""
        from dataclasses import FrozenInstanceError

        info = DiffLineInfo(LineType.ADDED, None, 5)
        with pytest.raises(FrozenInstanceError):
            info.new_line = 10  # type: ignore[misc]


class TestExistingDiffUtils:
    """Tests for existing diff utility functions."""

    def test_count_diff_lines(self) -> None:
        """Test counting additions and deletions."""
        diff = """+added line 1
-removed line 1
 context line
+added line 2
-removed line 2
-removed line 3
"""
        additions, deletions = count_diff_lines(diff)
        assert additions == 2
        assert deletions == 3

    def test_count_diff_lines_ignores_headers(self) -> None:
        """Test that file headers are not counted."""
        diff = """--- a/file.py
+++ b/file.py
+real addition
"""
        additions, deletions = count_diff_lines(diff)
        assert additions == 1
        assert deletions == 0

    def test_is_binary_diff(self) -> None:
        """Test binary diff detection."""
        assert is_binary_diff("Binary files differ") is True
        assert is_binary_diff("Binary files a/img.png and b/img.png differ") is True
        assert is_binary_diff("") is True
        assert is_binary_diff("+added line") is False

    def test_extract_hunks(self) -> None:
        """Test extracting hunks from diff."""
        diff = """@@ -1,3 +1,3 @@
 line 1
-old
+new
@@ -10,2 +10,2 @@
 line 10
-old 10
+new 10
"""
        hunks = extract_hunks(diff)
        assert len(hunks) == 2
        assert hunks[0].startswith("@@ -1,3 +1,3 @@")
        assert hunks[1].startswith("@@ -10,2 +10,2 @@")
