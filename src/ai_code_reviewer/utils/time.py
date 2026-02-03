# pylint: disable=missing-function-docstring,too-few-public-methods

from datetime import UTC, datetime
from typing import Protocol


class TimeProvider(Protocol):
    def now(self) -> datetime: ...  # pragma: no cover


class SystemTimeProvider:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedTimeProvider:
    def __init__(self, fixed_time: datetime) -> None:
        self._time = fixed_time

    def now(self) -> datetime:
        return self._time
