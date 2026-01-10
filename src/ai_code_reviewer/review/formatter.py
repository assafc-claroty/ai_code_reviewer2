"""Review output formatting.

Formats review results into markdown for GitLab/GitHub comments.
Single responsibility: convert review data to human-readable markdown.
"""

from ai_code_reviewer.schemas.review import (
    FileFinding,
    ReviewResult,
    Severity,
)

# Emoji mappings for severity levels
SEVERITY_EMOJI: dict[Severity, str] = {
    Severity.CRITICAL: "🔴",
    Severity.HIGH: "🟠",
    Severity.MEDIUM: "🟡",
    Severity.LOW: "🟢",
    Severity.INFO: "🔵",
}


class ReviewFormatter:
    """Formats review results into markdown output.

    Single responsibility: format review data for human consumption.
    """

    def format_summary(self, result: ReviewResult) -> str:
        """Format review summary as markdown.

        Args:
            result: The complete review result

        Returns:
            Markdown-formatted summary string
        """
        s = result.summary
        emoji = SEVERITY_EMOJI.get(s.risk_level, "")

        lines = [
            "## 🤖 AI Code Review Summary",
            "",
            f"**Risk Level:** {emoji} {s.risk_level.value.upper()}",
            f"**Can Merge:** {'✅ Yes' if s.can_merge else '❌ No'}",
            "",
            "### Summary",
            s.executive_summary,
            "",
            f"**Total Findings:** {s.total_findings_count}",
            f"**Blocking Issues:** {s.blocking_issues_count}",
        ]

        if s.recommendations:
            lines.extend(
                [
                    "",
                    "### Recommendations",
                ]
            )
            for rec in s.recommendations:
                lines.append(f"- {rec}")

        if result.cross_file_issues:
            lines.extend(
                [
                    "",
                    "### Cross-File Issues",
                ]
            )
            for issue in result.cross_file_issues:
                lines.append(f"- **[{issue.severity.value.upper()}]** {issue.message}")
                lines.append(f"  Files: {', '.join(issue.files)}")

        return "\n".join(lines)

    def format_inline_comment(self, finding: FileFinding) -> str:
        """Format a finding as an inline comment.

        Args:
            finding: The file finding to format

        Returns:
            Markdown-formatted inline comment string
        """
        emoji = SEVERITY_EMOJI.get(finding.severity, "")

        lines = [
            f"{emoji} **[{finding.severity.value.upper()}]** {finding.category.value}",
            "",
            finding.message,
        ]

        if finding.suggestion:
            lines.extend(
                [
                    "",
                    "**Suggestion:**",
                    finding.suggestion,
                ]
            )

        return "\n".join(lines)


def create_formatter() -> ReviewFormatter:
    """Create a review formatter instance.

    Returns:
        Configured ReviewFormatter
    """
    return ReviewFormatter()
