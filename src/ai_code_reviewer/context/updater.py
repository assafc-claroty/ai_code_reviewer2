"""Context update utilities for modifying context artifacts.

Provides immutable updates to context artifacts, following SRP by
separating context mutation logic from orchestration.
"""

from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    DiffContext,
    FileContext,
)
from ai_code_reviewer.utils.tokens import TokenEstimator, create_token_estimator


class ContextUpdater:
    """Updates context artifacts immutably.

    Separates context mutation logic from orchestration,
    following Single Responsibility Principle.
    """

    def __init__(self, token_estimator: TokenEstimator | None = None) -> None:
        self._token_estimator = token_estimator or create_token_estimator()

    def with_summarized_files(
        self,
        context: ContextArtifact,
        summarized_files: list[FileContext],
    ) -> ContextArtifact:
        """Create new context with summarized files.

        Args:
            context: Original context artifact
            summarized_files: Files after summarization

        Returns:
            New context artifact with updated files and recalculated tokens
        """
        new_diff_context = DiffContext(
            changed_files=summarized_files,
            total_additions=context.diff_context.total_additions,
            total_deletions=context.diff_context.total_deletions,
            total_files=context.diff_context.total_files,
        )

        total_tokens = self._calculate_total_tokens(context, new_diff_context)

        return ContextArtifact(
            artifact_id=context.artifact_id,
            run_id=context.run_id,
            created_at=context.created_at,
            mr_metadata=context.mr_metadata,
            diff_context=new_diff_context,
            repo_context=context.repo_context,
            related_context=context.related_context,
            total_tokens=total_tokens,
            summarization_applied=True,
            storage_path=context.storage_path,
        )

    def _calculate_total_tokens(
        self,
        context: ContextArtifact,
        diff_context: DiffContext,
    ) -> int:
        """Calculate total tokens for a context with given diff."""
        diff_tokens = sum(f.token_count for f in diff_context.changed_files)
        repo_tokens = self._token_estimator.estimate_repo_context_tokens(context.repo_context)
        related_tokens = self._token_estimator.estimate_related_context_tokens(
            context.related_context
        )
        return diff_tokens + repo_tokens + related_tokens


def create_context_updater(
    token_estimator: TokenEstimator | None = None,
) -> ContextUpdater:
    """Create a context updater instance.

    Args:
        token_estimator: Optional token estimator (uses default if None)

    Returns:
        Configured ContextUpdater
    """
    return ContextUpdater(token_estimator=token_estimator)
