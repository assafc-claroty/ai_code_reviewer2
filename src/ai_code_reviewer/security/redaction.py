"""Secret redaction utilities."""

import re
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# Default patterns for secret detection
DEFAULT_SECRET_PATTERNS = [
    # API keys and tokens
    r"(?i)(api[_-]?key|apikey)['\"]?\s*[:=]\s*['\"]?([a-zA-Z0-9_\-]{20,})['\"]?",
    r"(?i)(secret|password|passwd|pwd)['\"]?\s*[:=]\s*['\"]?([^\s'\"]{8,})['\"]?",
    r"(?i)(token|auth)['\"]?\s*[:=]\s*['\"]?([a-zA-Z0-9_\-]{20,})['\"]?",
    r"(?i)(private[_-]?key)['\"]?\s*[:=]\s*['\"]?([^\s'\"]+)['\"]?",
    # Bearer tokens
    r"Bearer\s+([A-Za-z0-9\-._~+/]+=*)",
    # AWS keys
    r"(?i)aws[_-]?(access[_-]?key[_-]?id|secret[_-]?access[_-]?key)['\"]?\s*[:=]\s*['\"]?([A-Za-z0-9/+=]{20,})['\"]?",
    # GitHub/GitLab tokens
    r"gh[pousr]_[A-Za-z0-9_]{36,}",
    r"glpat-[A-Za-z0-9\-]{20,}",
    # Generic secrets
    r"-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----",
    r"-----BEGIN\s+OPENSSH\s+PRIVATE\s+KEY-----",
]


class SecretRedactor:
    """Redacts secrets from text content."""

    def __init__(self, patterns: list[str] | None = None) -> None:
        """Initialize redactor.

        Args:
            patterns: List of regex patterns for secret detection
        """
        self._patterns = [
            re.compile(p) for p in (patterns or DEFAULT_SECRET_PATTERNS)
        ]
        self._logger = logger.bind(component="SecretRedactor")

    def redact(self, text: str) -> str:
        """Redact secrets from text.

        Args:
            text: Text to redact

        Returns:
            Text with secrets replaced by [REDACTED]
        """
        redacted = text
        redaction_count = 0

        for pattern in self._patterns:
            matches = pattern.findall(redacted)
            if matches:
                redaction_count += len(matches)
                redacted = pattern.sub(self._replacement, redacted)

        if redaction_count > 0:
            self._logger.debug("Redacted secrets", count=redaction_count)

        return redacted

    def _replacement(self, match: re.Match[str]) -> str:
        """Generate replacement for matched secret."""
        groups = match.groups()
        if len(groups) >= 2:
            # Pattern has label and value groups
            return f"{groups[0]}=[REDACTED]"
        return "[REDACTED]"

    def redact_dict(self, data: dict[str, Any]) -> dict[str, Any]:
        """Redact secrets from dictionary values.

        Args:
            data: Dictionary to redact

        Returns:
            Dictionary with secrets redacted
        """
        result = {}

        for key, value in data.items():
            if isinstance(value, str):
                result[key] = self.redact(value)
            elif isinstance(value, dict):
                result[key] = self.redact_dict(value)
            elif isinstance(value, list):
                result[key] = [
                    self.redact(v) if isinstance(v, str)
                    else self.redact_dict(v) if isinstance(v, dict)
                    else v
                    for v in value
                ]
            else:
                result[key] = value

        return result


def create_redactor(patterns: list[str] | None = None) -> SecretRedactor:
    """Create a secret redactor.

    Args:
        patterns: Optional custom patterns

    Returns:
        Configured redactor
    """
    return SecretRedactor(patterns=patterns)
