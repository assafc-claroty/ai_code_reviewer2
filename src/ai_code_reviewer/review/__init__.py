"""Review orchestration, formatting, and synthesis.

This module provides:
- ReviewOrchestrator for coordinating the full review pipeline
- ReviewFormatter for converting review results to markdown
- MetricsAggregator for collecting and calculating review metrics
- ReviewSynthesizer for cross-file analysis
- FileReviewer for individual file review
- ReviewServiceFactory for dependency injection
"""

from ai_code_reviewer.review.factory import schedule_review
from ai_code_reviewer.review.file_reviewer import FileReviewer, FileReviewResult
from ai_code_reviewer.review.formatter import ReviewFormatter, create_formatter
from ai_code_reviewer.review.metrics import MetricsAggregator, create_metrics_aggregator
from ai_code_reviewer.review.orchestrator import (
    ReviewOrchestrator,
    create_orchestrator,
)
from ai_code_reviewer.review.synthesizer import ReviewSynthesizer, SynthesisResult

__all__ = [
    "FileReviewResult",
    "FileReviewer",
    "MetricsAggregator",
    "ReviewFormatter",
    "ReviewOrchestrator",
    "ReviewSynthesizer",
    "SynthesisResult",
    "create_formatter",
    "create_metrics_aggregator",
    "create_orchestrator",
    "schedule_review",
]
