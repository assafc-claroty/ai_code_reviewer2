"""Validation utilities for review outputs.

Provides functions to truncate oversized fields and validate findings
individually to preserve valid findings when some fail validation.
"""

import json
from typing import Any

import structlog
from pydantic import ValidationError

from ai_code_reviewer.schemas.review import FileFinding

logger = structlog.get_logger(__name__)

# Field length limits matching schema constraints
MAX_MESSAGE_LENGTH = 2000
MAX_SUGGESTION_LENGTH = 2000
MAX_CODE_SNIPPET_LENGTH = 2000
TRUNCATION_SUFFIX = "\n... [truncated]"


def truncate_string(value: str | None, max_length: int) -> str | None:
    """Truncate a string to max_length, adding truncation suffix if needed."""
    if value is None:
        return None
    if len(value) <= max_length:
        return value
    suffix_len = len(TRUNCATION_SUFFIX)
    return value[: max_length - suffix_len] + TRUNCATION_SUFFIX


def sanitize_finding_dict(finding: dict[str, Any]) -> dict[str, Any]:
    """Sanitize a finding dict by truncating oversized string fields."""
    sanitized = dict(finding)

    if "message" in sanitized and isinstance(sanitized["message"], str):
        sanitized["message"] = truncate_string(sanitized["message"], MAX_MESSAGE_LENGTH)

    if "suggestion" in sanitized and isinstance(sanitized["suggestion"], str):
        sanitized["suggestion"] = truncate_string(sanitized["suggestion"], MAX_SUGGESTION_LENGTH)

    if "code_snippet" in sanitized and isinstance(sanitized["code_snippet"], str):
        sanitized["code_snippet"] = truncate_string(
            sanitized["code_snippet"], MAX_CODE_SNIPPET_LENGTH
        )

    return sanitized


def validate_findings_individually(
    raw_findings: list[dict[str, Any]],
) -> list[FileFinding]:
    """Validate findings one by one, returning only valid ones.

    Logs warnings for invalid findings but doesn't fail the entire batch.
    """
    valid_findings: list[FileFinding] = []
    log = logger.bind(component="FindingValidator")

    for i, raw_finding in enumerate(raw_findings):
        sanitized = sanitize_finding_dict(raw_finding)
        try:
            finding = FileFinding.model_validate(sanitized)
            valid_findings.append(finding)
        except ValidationError as e:
            log.warning(
                "Skipping invalid finding",
                finding_index=i,
                error=str(e),
                line_start=raw_finding.get("line_start"),
                line_end=raw_finding.get("line_end"),
            )

    return valid_findings


def salvage_findings_from_raw_output(raw_output: str) -> list[FileFinding]:
    """Attempt to salvage valid findings from raw LLM output.

    Used when full schema validation fails. Parses the JSON and validates
    findings individually, returning any that pass validation.
    """
    log = logger.bind(component="FindingSalvage")

    try:
        parsed = json.loads(raw_output)
    except json.JSONDecodeError as e:
        log.warning("Cannot parse raw output as JSON", error=str(e))
        return []

    raw_findings = parsed.get("findings", [])
    if not isinstance(raw_findings, list):
        log.warning("findings field is not a list", findings_type=type(raw_findings).__name__)
        return []

    valid = validate_findings_individually(raw_findings)
    log.info(
        "Salvaged findings from raw output",
        total=len(raw_findings),
        valid=len(valid),
        discarded=len(raw_findings) - len(valid),
    )
    return valid
