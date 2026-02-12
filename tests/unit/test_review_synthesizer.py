"""Tests for review synthesizer."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_code_reviewer.llm.base import TokenUsage
from ai_code_reviewer.review.synthesizer import ReviewSynthesizer, SynthesisResult
from ai_code_reviewer.schemas.review import (
    CrossFileIssue,
    Severity,
    SynthesisOutput,
)


class TestReviewSynthesizer:
    @pytest.fixture
    def mock_model_client(self) -> MagicMock:
        client = MagicMock()
        client.generate = AsyncMock()
        return client

    @pytest.fixture
    def mock_prompt_assembler(self) -> MagicMock:
        assembler = MagicMock()
        assembler.assemble_synthesis_prompt = MagicMock()
        return assembler

    @pytest.fixture
    def synthesizer(
        self,
        mock_model_client: MagicMock,
        mock_prompt_assembler: MagicMock,
    ) -> ReviewSynthesizer:
        return ReviewSynthesizer(
            model_client=mock_model_client,
            prompt_assembler=mock_prompt_assembler,
        )

    @pytest.mark.asyncio
    async def test_synthesize_calls_model_with_assembled_prompt(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        mock_prompt_assembler: MagicMock,
        sample_context_artifact,
    ) -> None:
        file_findings = [
            {"file": "test.py", "findings": [{"severity": "high"}]},
        ]

        mock_prompt = MagicMock()
        mock_prompt_assembler.assemble_synthesis_prompt.return_value = mock_prompt

        mock_synthesis_output = SynthesisOutput(
            summary="Test summary",
            risk_level=Severity.LOW,
            can_merge=True,
            cross_file_issues=[],
            recommendations=["Test recommendation"],
        )

        mock_result = MagicMock()
        mock_result.content = mock_synthesis_output
        mock_result.usage = TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150)
        mock_model_client.generate.return_value = mock_result

        await synthesizer.synthesize(sample_context_artifact, file_findings)

        mock_prompt_assembler.assemble_synthesis_prompt.assert_called_once_with(
            context_artifact=sample_context_artifact,
            file_findings=file_findings,
            project_id=None,
        )
        mock_model_client.generate.assert_called_once_with(
            prompt=mock_prompt,
            output_schema=SynthesisOutput,
        )

    @pytest.mark.asyncio
    async def test_synthesize_with_project_id(
        self,
        synthesizer: ReviewSynthesizer,
        mock_prompt_assembler: MagicMock,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        file_findings = []

        mock_synthesis_output = SynthesisOutput(
            summary="Test",
            risk_level=Severity.LOW,
            can_merge=True,
            cross_file_issues=[],
            recommendations=[],
        )
        mock_result = MagicMock()
        mock_result.content = mock_synthesis_output
        mock_result.usage = TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150)
        mock_model_client.generate.return_value = mock_result

        await synthesizer.synthesize(
            sample_context_artifact,
            file_findings,
            project_id="test-project",
        )

        mock_prompt_assembler.assemble_synthesis_prompt.assert_called_once()
        call_kwargs = mock_prompt_assembler.assemble_synthesis_prompt.call_args.kwargs
        assert call_kwargs["project_id"] == "test-project"

    @pytest.mark.asyncio
    async def test_synthesize_returns_synthesis_result(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        file_findings = []

        cross_file_issue = CrossFileIssue(
            files=["a.py", "b.py"],
            severity="high",
            category="architecture",
            message="Test issue",
            description="Test issue",
        )

        mock_synthesis_output = SynthesisOutput(
            summary="Test summary",
            risk_level=Severity.MEDIUM,
            can_merge=False,
            cross_file_issues=[cross_file_issue],
            recommendations=["Fix this", "Fix that"],
        )

        mock_result = MagicMock()
        mock_result.content = mock_synthesis_output
        mock_result.usage = TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150)
        mock_model_client.generate.return_value = mock_result

        result = await synthesizer.synthesize(sample_context_artifact, file_findings)

        assert isinstance(result, SynthesisResult)
        assert result.summary == "Test summary"
        assert result.risk_level == "medium"
        assert result.can_merge is False
        assert len(result.cross_file_issues) == 1
        assert result.cross_file_issues[0] is cross_file_issue
        assert result.recommendations == ["Fix this", "Fix that"]
        assert result.input_tokens == 100
        assert result.output_tokens == 50

    @pytest.mark.asyncio
    async def test_synthesize_handles_empty_file_findings(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        mock_synthesis_output = SynthesisOutput(
            summary="No issues",
            risk_level=Severity.LOW,
            can_merge=True,
            cross_file_issues=[],
            recommendations=[],
        )

        mock_result = MagicMock()
        mock_result.content = mock_synthesis_output
        mock_result.usage = TokenUsage(input_tokens=50, output_tokens=20, total_tokens=70)
        mock_model_client.generate.return_value = mock_result

        result = await synthesizer.synthesize(sample_context_artifact, [])

        assert result.summary == "No issues"
        assert result.can_merge is True

    @pytest.mark.asyncio
    async def test_synthesize_returns_safe_defaults_on_error(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        file_findings = []

        mock_model_client.generate.side_effect = RuntimeError("LLM error")

        result = await synthesizer.synthesize(sample_context_artifact, file_findings)

        assert "synthesis failed" in result.summary.lower()
        assert result.risk_level == "medium"
        assert result.can_merge is False
        assert result.cross_file_issues == []
        assert len(result.recommendations) > 0
        assert result.input_tokens == 0
        assert result.output_tokens == 0

    @pytest.mark.asyncio
    async def test_synthesize_logs_error_on_failure(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        file_findings = []

        mock_model_client.generate.side_effect = ValueError("Test error")

        result = await synthesizer.synthesize(sample_context_artifact, file_findings)

        assert result is not None
        assert result.can_merge is False

    @pytest.mark.asyncio
    async def test_synthesize_with_multiple_file_findings(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        file_findings = [
            {"file": "a.py", "findings": [{"severity": "high"}, {"severity": "low"}]},
            {"file": "b.py", "findings": [{"severity": "medium"}]},
            {"file": "c.py", "findings": []},
        ]

        mock_synthesis_output = SynthesisOutput(
            summary="Multiple files reviewed",
            risk_level=Severity.MEDIUM,
            can_merge=True,
            cross_file_issues=[],
            recommendations=[],
        )

        mock_result = MagicMock()
        mock_result.content = mock_synthesis_output
        mock_result.usage = TokenUsage(input_tokens=200, output_tokens=100, total_tokens=300)
        mock_model_client.generate.return_value = mock_result

        result = await synthesizer.synthesize(sample_context_artifact, file_findings)

        assert result.summary == "Multiple files reviewed"
        assert result.input_tokens == 200
        assert result.output_tokens == 100

    @pytest.mark.asyncio
    async def test_synthesize_with_high_risk_level(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        mock_synthesis_output = SynthesisOutput(
            summary="Critical issues found",
            risk_level=Severity.CRITICAL,
            can_merge=False,
            cross_file_issues=[],
            recommendations=["Immediate action required"],
        )

        mock_result = MagicMock()
        mock_result.content = mock_synthesis_output
        mock_result.usage = TokenUsage(input_tokens=150, output_tokens=75, total_tokens=225)
        mock_model_client.generate.return_value = mock_result

        result = await synthesizer.synthesize(sample_context_artifact, [])

        assert result.risk_level == "critical"
        assert result.can_merge is False

    @pytest.mark.asyncio
    async def test_synthesize_preserves_cross_file_issue_details(
        self,
        synthesizer: ReviewSynthesizer,
        mock_model_client: MagicMock,
        sample_context_artifact,
    ) -> None:
        cross_file_issue = CrossFileIssue(
            files=["auth.py", "user.py", "session.py"],
            severity="high",
            category="security",
            message="Authentication bypass vulnerability",
            description="Authentication bypass vulnerability",
        )

        mock_synthesis_output = SynthesisOutput(
            summary="Security issue",
            risk_level=Severity.HIGH,
            can_merge=False,
            cross_file_issues=[cross_file_issue],
            recommendations=["Review authentication logic"],
        )

        mock_result = MagicMock()
        mock_result.content = mock_synthesis_output
        mock_result.usage = TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150)
        mock_model_client.generate.return_value = mock_result

        result = await synthesizer.synthesize(sample_context_artifact, [])

        assert len(result.cross_file_issues) == 1
        issue = result.cross_file_issues[0]
        assert issue.files == ["auth.py", "user.py", "session.py"]
        assert issue.severity == "high"
        assert issue.category == "security"
        assert "authentication" in issue.description.lower()
