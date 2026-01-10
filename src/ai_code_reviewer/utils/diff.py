"""Diff parsing utilities.

Single responsibility: parse and analyze diff content.
"""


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
