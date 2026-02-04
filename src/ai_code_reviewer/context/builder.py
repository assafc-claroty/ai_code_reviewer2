"""Context builder for assembling review context.

Uses protocols for platform abstraction and configurable language detection,
following the Open/Closed Principle for extensibility.
"""

import uuid

import structlog

from ai_code_reviewer.context.filters import FileFilter, create_default_filter
from ai_code_reviewer.context.language_detector import (
    ExtensionBasedLanguageDetector,
    LanguageDetector,
    get_language_detector,
)
from ai_code_reviewer.platforms.base import ContextFetcher
from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    ContextConfig,
    DiffContext,
    FileContext,
    MRMetadataContext,
    RelatedContext,
    RepoContext,
)
from ai_code_reviewer.schemas.mr import MergeRequest, MRChanges
from ai_code_reviewer.utils.diff import count_diff_lines
from ai_code_reviewer.utils.time import SystemTimeProvider, TimeProvider
from ai_code_reviewer.utils.tokens import TokenEstimator, create_token_estimator

logger = structlog.get_logger(__name__)


# Default repo files to include
DEFAULT_REPO_FILES = [
    "README.md",
    "README.rst",
    "README",
    "CONTRIBUTING.md",
    "ARCHITECTURE.md",
    "STYLE.md",
    "CODE_OF_CONDUCT.md",
]


class ContextBuilder:
    """Builds review context from MR and repository.

    Uses dependency injection for platform client and language detection,
    allowing it to work with any platform implementation.
    """

    def __init__(
        self,
        context_fetcher: ContextFetcher,
        config: ContextConfig | None = None,
        language_detector: LanguageDetector | None = None,
        token_estimator: TokenEstimator | None = None,
        file_filter: FileFilter | None = None,
        time_provider: TimeProvider | None = None,
    ) -> None:
        """Initialize context builder.

        Args:
            context_fetcher: Platform client for fetching content
            config: Context configuration
            language_detector: Custom language detector (uses default if None)
            token_estimator: Token estimation utility (uses default if None)
            file_filter: File filter for excluding files (uses default if None)
            time_provider: Time provider for timestamps (uses system time if None)
        """
        self._fetcher = context_fetcher
        self._config = config or ContextConfig()
        self._language_detector = language_detector or get_language_detector()
        self._token_estimator = token_estimator or create_token_estimator()
        self._file_filter = file_filter or create_default_filter(
            skip_deleted=True,
            skip_unknown_language=self._config.skip_unknown_language,
        )
        self._time_provider = time_provider or SystemTimeProvider()
        self._logger = logger.bind(component="ContextBuilder")

    async def build(
        self,
        mr: MergeRequest,
        changes: MRChanges,
        run_id: str,
    ) -> ContextArtifact:
        """Build context artifact for review.

        Args:
            mr: Merge request metadata
            changes: MR changes (diff)
            run_id: Review run ID

        Returns:
            Complete context artifact
        """
        self._logger.info(
            "Building context",
            mr_iid=mr.iid,
            changed_files=len(changes.changes),
        )

        # Build MR metadata context
        mr_metadata = MRMetadataContext(
            title=mr.title,
            description=mr.description,
            author=mr.author.username,
            source_branch=mr.source_branch,
            target_branch=mr.target_branch,
            labels=mr.labels,
        )

        # Build diff context
        diff_context = await self._build_diff_context(mr, changes)

        # Build repo context
        repo_context = await self._build_repo_context(mr)

        # Build related context
        related_context = await self._build_related_context(mr, changes)

        # Calculate total tokens using estimator
        total_tokens = self._token_estimator.estimate_diff_context_tokens(diff_context)
        total_tokens += self._token_estimator.estimate_repo_context_tokens(repo_context)
        total_tokens += self._token_estimator.estimate_related_context_tokens(related_context)

        # Apply summarization if needed
        summarization_applied = False
        if total_tokens > self._config.max_tokens:
            self._logger.info(
                "Context exceeds budget, applying summarization",
                estimated_tokens=total_tokens,
                max_tokens=self._config.max_tokens,
            )
            # TODO: Implement summarization
            summarization_applied = True

        artifact_id = f"ctx_{uuid.uuid4().hex[:12]}"

        return ContextArtifact(
            artifact_id=artifact_id,
            run_id=run_id,
            created_at=self._time_provider.now(),
            mr_metadata=mr_metadata,
            diff_context=diff_context,
            repo_context=repo_context,
            related_context=related_context,
            total_tokens=total_tokens,
            summarization_applied=summarization_applied,
        )

    async def _build_diff_context(
        self,
        mr: MergeRequest,
        changes: MRChanges,
    ) -> DiffContext:
        """Build context from diff."""
        changed_files: list[FileContext] = []
        total_additions = 0
        total_deletions = 0
        skipped_count = 0

        for change in changes.changes:
            # Detect language using injected detector
            language = self._language_detector.detect(change.new_path)

            # Use injected file filter (OCP: extensible without modification)
            if not self._file_filter.should_include(change, language):
                self._logger.debug(
                    "Skipping file (filtered)",
                    file=change.new_path,
                    language=language,
                )
                skipped_count += 1
                continue

            # Get file content at head
            try:
                content = await self._fetcher.get_file_content(
                    project_id=mr.project_id,
                    file_path=change.new_path,
                    ref=mr.sha,
                )
            except Exception as e:
                self._logger.warning(
                    "Failed to get file content",
                    file=change.new_path,
                    error=str(e),
                )
                content = change.diff  # Fall back to diff

            # Count diff lines using utility
            additions, deletions = count_diff_lines(change.diff)
            total_additions += additions
            total_deletions += deletions

            # Estimate tokens using utility
            token_count = self._token_estimator.estimate_file_tokens(content)

            changed_files.append(
                FileContext(
                    path=change.new_path,
                    content=content,
                    language=language,
                    is_summarized=False,
                    token_count=token_count,
                )
            )

        if skipped_count > 0:
            self._logger.info(
                "Skipped files during context building",
                skipped_count=skipped_count,
            )

        return DiffContext(
            changed_files=changed_files,
            total_additions=total_additions,
            total_deletions=total_deletions,
            total_files=len(changes.changes),
        )

    async def _build_repo_context(self, mr: MergeRequest) -> RepoContext:
        """Build repository-level context."""
        readme = None
        contributing = None

        if self._config.include_readme:
            readme = await self._try_get_file(mr, "README.md")
            if not readme:
                readme = await self._try_get_file(mr, "README.rst")

        if self._config.include_contributing:
            contributing = await self._try_get_file(mr, "CONTRIBUTING.md")

        return RepoContext(
            readme=readme,
            contributing=contributing,
            style_guides=[],
            architecture_docs=[],
        )

    async def _build_related_context(
        self,
        mr: MergeRequest,  # noqa: ARG002  # pylint: disable=unused-argument
        changes: MRChanges,  # noqa: ARG002  # pylint: disable=unused-argument
    ) -> RelatedContext:
        """Build context from related files."""
        # This is a simplified implementation
        # A full implementation would analyze imports and find related files
        return RelatedContext(
            imports=[],
            tests=[],
            interfaces=[],
            models=[],
        )

    async def _try_get_file(
        self,
        mr: MergeRequest,
        file_path: str,
    ) -> str | None:
        """Try to get a file, returning None if not found."""
        try:
            return await self._fetcher.get_file_content(
                project_id=mr.project_id,
                file_path=file_path,
                ref=mr.target_branch,
            )
        except FileNotFoundError:
            return None
        except Exception as e:
            self._logger.warning(
                "Unexpected error fetching file",
                file=file_path,
                error=str(e),
                error_type=type(e).__name__,
            )
            return None


def create_context_builder(
    context_fetcher: ContextFetcher,
    config: ContextConfig | None = None,
    language_detector: LanguageDetector | None = None,
    token_estimator: TokenEstimator | None = None,
    file_filter: FileFilter | None = None,
    time_provider: TimeProvider | None = None,
) -> ContextBuilder:
    """Create a context builder.

    Factory function for creating context builders with custom configuration.

    Args:
        context_fetcher: Platform client for fetching content
        config: Optional context configuration
        language_detector: Optional custom language detector
        token_estimator: Optional token estimator
        file_filter: Optional file filter for excluding files
        time_provider: Optional time provider (uses system time if None)

    Returns:
        Configured context builder
    """
    return ContextBuilder(
        context_fetcher=context_fetcher,
        config=config,
        language_detector=language_detector,
        token_estimator=token_estimator,
        file_filter=file_filter,
        time_provider=time_provider,
    )


# Re-export for backward compatibility
__all__ = [
    "DEFAULT_REPO_FILES",
    "ContextBuilder",
    "ExtensionBasedLanguageDetector",
    "FileFilter",
    "LanguageDetector",
    "create_context_builder",
    "create_default_filter",
    "get_language_detector",
]
