"""Prometheus metrics for monitoring."""

from prometheus_client import Counter, Gauge, Histogram, Info

# Application info
APP_INFO = Info("ai_code_reviewer", "AI Code Reviewer application info")

# Request metrics
WEBHOOK_REQUESTS = Counter(
    "ai_code_reviewer_webhook_requests_total",
    "Total webhook requests received",
    ["platform", "event_type", "status"],
)

REVIEWS_STARTED = Counter(
    "ai_code_reviewer_reviews_started_total",
    "Total reviews started",
    ["platform", "trigger"],
)

REVIEWS_COMPLETED = Counter(
    "ai_code_reviewer_reviews_completed_total",
    "Total reviews completed",
    ["platform", "status"],
)

# Review metrics
REVIEW_DURATION = Histogram(
    "ai_code_reviewer_review_duration_seconds",
    "Review duration in seconds",
    ["platform"],
    buckets=[5, 10, 30, 60, 120, 300, 600],
)

REVIEW_FILES = Histogram(
    "ai_code_reviewer_review_files",
    "Number of files reviewed",
    buckets=[1, 5, 10, 20, 50, 100],
)

REVIEW_FINDINGS = Histogram(
    "ai_code_reviewer_review_findings",
    "Number of findings per review",
    ["severity"],
    buckets=[0, 1, 5, 10, 20, 50, 100],
)

# LLM metrics
LLM_REQUESTS = Counter(
    "ai_code_reviewer_llm_requests_total",
    "Total LLM API requests",
    ["model", "status"],
)

LLM_TOKENS_INPUT = Counter(
    "ai_code_reviewer_llm_tokens_input_total",
    "Total input tokens consumed",
    ["model"],
)

LLM_TOKENS_OUTPUT = Counter(
    "ai_code_reviewer_llm_tokens_output_total",
    "Total output tokens generated",
    ["model"],
)

LLM_LATENCY = Histogram(
    "ai_code_reviewer_llm_latency_seconds",
    "LLM API latency in seconds",
    ["model"],
    buckets=[0.5, 1, 2, 5, 10, 30, 60],
)

LLM_COST_USD = Counter(
    "ai_code_reviewer_llm_cost_usd_total",
    "Estimated LLM cost in USD",
    ["model"],
)

# GitLab API metrics
GITLAB_REQUESTS = Counter(
    "ai_code_reviewer_gitlab_requests_total",
    "Total GitLab API requests",
    ["endpoint", "status"],
)

GITLAB_LATENCY = Histogram(
    "ai_code_reviewer_gitlab_latency_seconds",
    "GitLab API latency in seconds",
    ["endpoint"],
    buckets=[0.1, 0.5, 1, 2, 5, 10],
)

# Comment metrics
COMMENTS_PUBLISHED = Counter(
    "ai_code_reviewer_comments_published_total",
    "Total comments published",
    ["type"],  # "inline" or "summary"
)

COMMENTS_DEDUPLICATED = Counter(
    "ai_code_reviewer_comments_deduplicated_total",
    "Comments skipped due to deduplication",
)

# Active reviews gauge
ACTIVE_REVIEWS = Gauge(
    "ai_code_reviewer_active_reviews",
    "Number of currently active reviews",
)

# File cache metrics
FILE_CACHE_HITS = Counter(
    "ai_code_reviewer_file_cache_hits_total",
    "Total file cache hits",
    ["level"],  # "l1" (in-memory) or "l2" (redis)
)

FILE_CACHE_MISSES = Counter(
    "ai_code_reviewer_file_cache_misses_total",
    "Total file cache misses",
    ["level"],  # "all" when both levels miss
)


def init_metrics(version: str) -> None:
    """Initialize metrics with application info.

    Args:
        version: Application version
    """
    APP_INFO.info(
        {
            "version": version,
        }
    )


def record_review_metrics(
    platform: str,
    duration_seconds: float,
    files_count: int,
    _findings_count: int,
    findings_by_severity: dict[str, int],
    input_tokens: int,
    output_tokens: int,
    cost_usd: float,
    model: str,
    status: str,
) -> None:
    """Record metrics for a completed review.

    Args:
        platform: Platform (gitlab, github)
        duration_seconds: Total duration
        files_count: Number of files reviewed
        findings_count: Total findings
        findings_by_severity: Findings count by severity
        input_tokens: Total input tokens
        output_tokens: Total output tokens
        cost_usd: Estimated cost
        model: Model used
        status: Review status (completed, failed)
    """
    REVIEWS_COMPLETED.labels(platform=platform, status=status).inc()
    REVIEW_DURATION.labels(platform=platform).observe(duration_seconds)
    REVIEW_FILES.observe(files_count)

    for severity, count in findings_by_severity.items():
        REVIEW_FINDINGS.labels(severity=severity).observe(count)

    LLM_TOKENS_INPUT.labels(model=model).inc(input_tokens)
    LLM_TOKENS_OUTPUT.labels(model=model).inc(output_tokens)
    LLM_COST_USD.labels(model=model).inc(cost_usd)
