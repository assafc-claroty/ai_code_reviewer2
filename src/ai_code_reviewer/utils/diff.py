"""Diff parsing utilities.

Single responsibility: parse and analyze diff content.
"""

import re
from dataclasses import dataclass
from enum import Enum


class LineType(str, Enum):
    ADDED = "added"
    DELETED = "deleted"
    CONTEXT = "context"


@dataclass(frozen=True)
class DiffLineInfo:
    line_type: LineType
    old_line: int | None
    new_line: int | None


@dataclass
class FileDiffMapping:
    file_path: str
    lines: dict[int, DiffLineInfo]

    def get_position(  # pylint: disable=missing-function-docstring
        self, new_line_number: int
    ) -> DiffLineInfo | None:
        return self.lines.get(new_line_number)

    def has_new_line(  # pylint: disable=missing-function-docstring
        self, new_line_number: int
    ) -> bool:
        return new_line_number in self.lines


HUNK_HEADER_PATTERN = re.compile(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def parse_diff_mapping(  # pylint: disable=missing-function-docstring
    diff: str, file_path: str
) -> FileDiffMapping:
    lines: dict[int, DiffLineInfo] = {}
    old_line = 0
    new_line = 0

    for line in diff.split("\n"):
        if line.startswith("@@"):
            match = HUNK_HEADER_PATTERN.match(line)
            if match:
                old_line = int(match.group(1))
                new_line = int(match.group(2))
            continue

        if line.startswith("---") or line.startswith("+++"):
            continue

        if not line:
            continue

        if line.startswith("+"):
            lines[new_line] = DiffLineInfo(
                line_type=LineType.ADDED,
                old_line=None,
                new_line=new_line,
            )
            new_line += 1
        elif line.startswith("-"):
            old_line += 1
        elif line.startswith(" ") or line.startswith("\\"):
            if not line.startswith("\\"):
                lines[new_line] = DiffLineInfo(
                    line_type=LineType.CONTEXT,
                    old_line=old_line,
                    new_line=new_line,
                )
                old_line += 1
                new_line += 1

    return FileDiffMapping(file_path=file_path, lines=lines)


def build_diff_mappings(  # pylint: disable=missing-function-docstring
    changes: list[tuple[str, str]],
) -> dict[str, FileDiffMapping]:
    return {file_path: parse_diff_mapping(diff, file_path) for file_path, diff in changes}


def count_diff_lines(diff: str) -> tuple[int, int]:
    """Count additions and deletions in a unified diff.

    Args:
        diff: Unified diff string

    Returns:
        Tuple of (additions, deletions)
    """
    additions = 0
    deletions = 0

    for line in diff.split("\n"):
        if line.startswith("+") and not line.startswith("+++"):
            additions += 1
        elif line.startswith("-") and not line.startswith("---"):
            deletions += 1

    return additions, deletions


def is_binary_diff(diff: str) -> bool:
    """Check if diff represents a binary file.

    Args:
        diff: Unified diff string

    Returns:
        True if the diff indicates a binary file
    """
    return "Binary files" in diff or diff.strip() == ""


def extract_hunks(diff: str) -> list[str]:
    """Extract individual hunks from a unified diff.

    Args:
        diff: Unified diff string

    Returns:
        List of hunk strings (each starting with @@)
    """
    hunks: list[str] = []
    current_hunk: list[str] = []

    for line in diff.split("\n"):
        if line.startswith("@@"):
            if current_hunk:
                hunks.append("\n".join(current_hunk))
            current_hunk = [line]
        elif current_hunk:
            current_hunk.append(line)

    if current_hunk:
        hunks.append("\n".join(current_hunk))

    return hunks
