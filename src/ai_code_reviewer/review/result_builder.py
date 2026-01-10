"""Review result building utilities.

Extracts result construction logic from orchestrator (Single Responsibility Principle).
"""

from datetime import UTC, datetime

from ai_code_reviewer.review.file_reviewer import FileReviewResult
from ai_code_reviewer.review.formatter import ReviewFormatter
from ai_code_reviewer.review.synthesizer import SynthesisResult
from ai_code_reviewer.schemas.mr import MergeRequest
from ai_code_reviewer.schemas.review import (
    FileFinding,
    InlineComment,
    ReviewResult,
    ReviewSummary,
    Severity,
)


class ReviewResultBuilder:
    """Builds review results from file reviews and synthesis."""

    def __init__(self, formatter: ReviewFormatter) -> None:
        """Initialize builder.

        Args:
            formatter: Formatter for inline comments
        """
        self._formatter = formatter

    def build(
        self,
        run_id: str,
        mr: MergeRequest,
        file_results: list[FileReviewResult],
        synthesis: SynthesisResult,
    ) -> ReviewResult:
        """Build the final review result from file reviews and synthesis."""
        all_findings = self._collect_findings(file_results)
        summary = self._build_summary(all_findings, synthesis)
        inline_comments = self._build_inline_comments(all_findings, run_id)

        return ReviewResult(
            run_id=run_id,
            mr_iid=mr.iid,
            project_id=mr.project_id,
            created_at=datetime.now(UTC),
            summary=summary,
            file_findings=all_findings,
            cross_file_issues=synthesis.cross_file_issues,
            inline_comments=inline_comments,
        )

    def build_empty(self, run_id: str, mr: MergeRequest) -> ReviewResult:
        """Create an empty result for MRs with no changes."""
        return ReviewResult(
            run_id=run_id,
            mr_iid=mr.iid,
            project_id=mr.project_id,
            created_at=datetime.now(UTC),
            summary=ReviewSummary(
                executive_summary="No changes to review.",
                risk_level=Severity.INFO,
                can_merge=True,
                blocking_issues_count=0,
                total_findings_count=0,
                recommendations=[],
            ),
            file_findings=[],
            cross_file_issues=[],
            inline_comments=[],
        )

    def _collect_findings(self, file_results: list[FileReviewResult]) -> list[FileFinding]:
        """Collect all findings from file results."""
        return [f for r in file_results for f in r.findings]

    def _build_summary(
        self,
        all_findings: list[FileFinding],
        synthesis: SynthesisResult,
    ) -> ReviewSummary:
        """Build review summary from findings and synthesis."""
        return ReviewSummary(
            executive_summary=synthesis.summary,
            risk_level=Severity(synthesis.risk_level),
            can_merge=synthesis.can_merge,
            blocking_issues_count=sum(1 for f in all_findings if f.is_blocking),
            total_findings_count=len(all_findings),
            recommendations=synthesis.recommendations,
        )

    def _build_inline_comments(
        self,
        all_findings: list[FileFinding],
        run_id: str,
    ) -> list[InlineComment]:
        """Build inline comments from findings."""
        return [
            InlineComment(
                file_path=f.file_path,
                line=f.line_start,
                body=self._formatter.format_inline_comment(f),
                finding_id=f"{run_id}_{i}",
            )
            for i, f in enumerate(all_findings)
        ]


def create_result_builder(formatter: ReviewFormatter) -> ReviewResultBuilder:
    """Create a review result builder."""
    return ReviewResultBuilder(formatter)
