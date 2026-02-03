"""Logging utilities for structured operation logging."""

# pylint: disable=missing-function-docstring

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import structlog


@contextmanager
def log_operation(
    logger: structlog.stdlib.BoundLogger,
    operation: str,
    **context: Any,
) -> Generator[structlog.stdlib.BoundLogger]:
    log = logger.bind(**context)
    log.info(f"Starting {operation}")
    try:
        yield log
        log.info(f"Completed {operation}")
    except Exception as e:
        log.error(f"Failed {operation}", error=str(e), error_type=type(e).__name__)
        raise
