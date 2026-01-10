"""Timing utilities for duration calculations.

Single responsibility: provide consistent timing measurement helpers.
Extracted to avoid duplication of duration calculation patterns (DRY).
"""

from datetime import UTC, datetime


def elapsed_ms(start: datetime) -> int:
    """Calculate elapsed milliseconds since start time.

    Args:
        start: Start timestamp (must be timezone-aware UTC)

    Returns:
        Elapsed time in milliseconds as integer

    Example:
        >>> start = datetime.now(UTC)
        >>> # ... do some work ...
        >>> duration = elapsed_ms(start)
    """
    return int((datetime.now(UTC) - start).total_seconds() * 1000)


def utc_now() -> datetime:
    """Return current UTC time with timezone info.

    Convenience function for consistent UTC timestamp creation.

    Returns:
        Current datetime in UTC timezone
    """
    return datetime.now(UTC)
