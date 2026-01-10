"""Token estimation utilities.

Single responsibility: estimate token counts for various content types.
"""

from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    DiffContext,
    RelatedContext,
    RepoContext,
)


class TokenEstimator:
    """Estimates token counts for content.

    Uses simple character-based estimation (4 chars ≈ 1 token).
    For more accurate counts, use the LLM's count_tokens method.
    """

    # Average characters per token (rough estimate)
    CHARS_PER_TOKEN = 4

    def estimate_text_tokens(self, text: str) -> int:
        """Estimate tokens in text string.

        Args:
            text: Text to estimate

        Returns:
            Estimated token count
        """
        return len(text) // self.CHARS_PER_TOKEN

    def estimate_file_tokens(self, content: str) -> int:
        """Estimate tokens in file content.

        Args:
            content: File content

        Returns:
            Estimated token count
        """
        return self.estimate_text_tokens(content)

    def estimate_diff_context_tokens(self, diff_context: DiffContext) -> int:
        """Estimate tokens in diff context.

        Args:
            diff_context: Diff context with changed files

        Returns:
            Estimated token count
        """
        return sum(file.token_count for file in diff_context.changed_files)

    def estimate_repo_context_tokens(self, repo_context: RepoContext) -> int:
        """Estimate tokens in repository context.

        Args:
            repo_context: Repository context

        Returns:
            Estimated token count
        """
        total = 0

        if repo_context.readme:
            total += self.estimate_text_tokens(repo_context.readme)
        if repo_context.contributing:
            total += self.estimate_text_tokens(repo_context.contributing)

        return total

    def estimate_related_context_tokens(self, related_context: RelatedContext) -> int:
        """Estimate tokens in related context.

        Args:
            related_context: Related files context

        Returns:
            Estimated token count
        """
        total = 0

        for file in related_context.imports:
            total += file.token_count
        for file in related_context.tests:
            total += file.token_count

        return total

    def estimate_context_artifact_tokens(self, context: ContextArtifact) -> int:
        """Estimate total tokens in context artifact.

        Args:
            context: Complete context artifact

        Returns:
            Estimated total token count
        """
        return (
            self.estimate_diff_context_tokens(context.diff_context)
            + self.estimate_repo_context_tokens(context.repo_context)
            + self.estimate_related_context_tokens(context.related_context)
        )


def create_token_estimator() -> TokenEstimator:
    """Create a token estimator instance.

    Returns:
        Configured TokenEstimator
    """
    return TokenEstimator()
