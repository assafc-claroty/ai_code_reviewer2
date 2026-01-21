"""Review metrics aggregation and cost estimation.

Single responsibility: aggregate metrics from review operations
and estimate costs for LLM usage.
"""

from dataclasses import dataclass
from typing import ClassVar

from ai_code_reviewer.review.file_reviewer import FileReviewResult
from ai_code_reviewer.review.synthesizer import SynthesisResult
from ai_code_reviewer.schemas.context import ContextArtifact
from ai_code_reviewer.schemas.review import RunMetrics


@dataclass(frozen=True)
class ModelPricing:
    """Pricing configuration for a model (per million tokens)."""

    input_cost_per_million: float
    output_cost_per_million: float


class MetricsAggregator:
    """Aggregates metrics from review operations.

    Single responsibility: collect and calculate review run metrics.
    """

    # Default pricing (Gemini 2.5 Flash)
    DEFAULT_PRICING: ClassVar[ModelPricing] = ModelPricing(
        input_cost_per_million=0.30,
        output_cost_per_million=2.50,
    )

    # Model-specific pricing
    MODEL_PRICING: ClassVar[dict[str, ModelPricing]] = {
        "gemini-2.5-flash": ModelPricing(0.30, 2.50),
        "gemini-2.5-pro": ModelPricing(1.25, 10.00),
        "gemini-1.5-flash": ModelPricing(0.075, 0.30),
        "gemini-1.5-pro": ModelPricing(1.25, 5.00),
        "gemini-2.0-flash-exp": ModelPricing(0.075, 0.30),
    }

    def __init__(self, model_name: str | None = None) -> None:
        """Initialize metrics aggregator.

        Args:
            model_name: Model name for cost estimation (uses default if not found)
        """
        self._pricing = self.MODEL_PRICING.get(model_name or "", self.DEFAULT_PRICING)

    def aggregate(
        self,
        file_results: list[FileReviewResult],
        synthesis: SynthesisResult,
        context: ContextArtifact,
        context_build_ms: int,
        llm_call_ms: int,
        publish_ms: int,
        total_duration_ms: int,
    ) -> RunMetrics:
        """Aggregate metrics from review components.

        Args:
            file_results: Results from individual file reviews
            synthesis: Result from synthesis step
            context: The context artifact used
            context_build_ms: Time spent building context
            llm_call_ms: Time spent in LLM calls
            publish_ms: Time spent publishing comments
            total_duration_ms: Total review duration

        Returns:
            Aggregated run metrics
        """
        # Sum tokens from file reviews
        total_input_tokens = sum(r.input_tokens for r in file_results)
        total_output_tokens = sum(r.output_tokens for r in file_results)

        # Add synthesis tokens
        total_input_tokens += synthesis.input_tokens
        total_output_tokens += synthesis.output_tokens

        # Count total findings
        total_findings = sum(len(r.findings) for r in file_results)

        return RunMetrics(
            total_duration_ms=total_duration_ms,
            context_build_ms=context_build_ms,
            llm_call_ms=llm_call_ms,
            publish_ms=publish_ms,
            input_tokens=total_input_tokens,
            output_tokens=total_output_tokens,
            total_cost_usd=self.estimate_cost(total_input_tokens, total_output_tokens),
            files_reviewed=len(context.diff_context.changed_files),
            findings_count=total_findings,
        )

    def estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate cost in USD for token usage.

        Args:
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens

        Returns:
            Estimated cost in USD
        """
        input_cost = (input_tokens / 1_000_000) * self._pricing.input_cost_per_million
        output_cost = (output_tokens / 1_000_000) * self._pricing.output_cost_per_million
        return input_cost + output_cost


def create_metrics_aggregator(model_name: str | None = None) -> MetricsAggregator:
    """Create a metrics aggregator instance.

    Args:
        model_name: Model name for cost estimation

    Returns:
        Configured MetricsAggregator
    """
    return MetricsAggregator(model_name=model_name)
