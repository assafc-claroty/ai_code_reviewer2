"""Tests for review service factory."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import SecretStr

from ai_code_reviewer.config import Settings
from ai_code_reviewer.review.factory import ReviewServiceComponents, ReviewServiceFactory
from ai_code_reviewer.schemas.mr import ReviewRequest


class TestReviewServiceComponents:
    def test_init_stores_all_components(self) -> None:
        context_fetcher = MagicMock()
        model_client = MagicMock()
        comment_publisher = MagicMock()
        prompt_store = MagicMock()
        formatter = MagicMock()
        metrics_aggregator = MagicMock()

        components = ReviewServiceComponents(
            context_fetcher=context_fetcher,
            model_client=model_client,
            comment_publisher=comment_publisher,
            prompt_store=prompt_store,
            formatter=formatter,
            metrics_aggregator=metrics_aggregator,
        )

        assert components.context_fetcher is context_fetcher
        assert components.model_client is model_client
        assert components.comment_publisher is comment_publisher
        assert components.prompt_store is prompt_store
        assert components.formatter is formatter
        assert components.metrics_aggregator is metrics_aggregator

    @pytest.mark.asyncio
    async def test_close_calls_close_on_components_with_close_method(self) -> None:
        context_fetcher = MagicMock()
        context_fetcher.close = AsyncMock()
        model_client = MagicMock()
        model_client.close = AsyncMock()

        components = ReviewServiceComponents(
            context_fetcher=context_fetcher,
            model_client=model_client,
            comment_publisher=MagicMock(),
            prompt_store=MagicMock(),
            formatter=MagicMock(),
            metrics_aggregator=MagicMock(),
        )

        await components.close()

        context_fetcher.close.assert_called_once()
        model_client.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_handles_components_without_close_method(self) -> None:
        components = ReviewServiceComponents(
            context_fetcher=MagicMock(spec=[]),
            model_client=MagicMock(spec=[]),
            comment_publisher=MagicMock(),
            prompt_store=MagicMock(),
            formatter=MagicMock(),
            metrics_aggregator=MagicMock(),
        )

        await components.close()


class TestReviewServiceFactory:
    @pytest.fixture
    def test_settings(self, tmp_path) -> Settings:
        prompts_dir = tmp_path / "prompts"
        prompts_dir.mkdir()

        return Settings(
            gitlab_token=SecretStr("test-token"),
            gemini_api_key=SecretStr("test-api-key"),
            gitlab_url="https://gitlab.example.com",
            prompts_dir=prompts_dir,
        )

    def test_create_gitlab_components_raises_error_without_token(self) -> None:
        settings = Settings(
            gitlab_token=None,
            gemini_api_key=SecretStr("test-key"),
        )

        with pytest.raises(ValueError, match="GITLAB_TOKEN not configured"):
            ReviewServiceFactory.create_gitlab_components(settings)

    def test_create_github_components_raises_error_without_token(self, test_settings) -> None:
        settings = Settings(
            gitlab_token=test_settings.gitlab_token,
            gemini_api_key=SecretStr("test-key"),
            github_token=None,
            prompts_dir=test_settings.prompts_dir,
        )
        with pytest.raises(ValueError, match="GITHUB_TOKEN not configured"):
            ReviewServiceFactory.create_github_components(settings, owner="org", repo="repo")

    def test_create_github_components_creates_all_components(self, test_settings) -> None:
        with (
            patch("ai_code_reviewer.platforms.github.http_client.GitHubHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
        ):
            test_settings.github_token = SecretStr("gh-token")
            mock_create_client.return_value = MagicMock(model_name="test-model")

            components = ReviewServiceFactory.create_github_components(
                test_settings, owner="org", repo="repo"
            )

            assert components.context_fetcher is not None
            assert components.model_client is not None
            assert components.comment_publisher is not None
            assert components.prompt_store is not None
            assert components.formatter is not None
            assert components.metrics_aggregator is not None

    def test_create_gitlab_components_creates_all_components(self, test_settings) -> None:
        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
        ):
            mock_create_client.return_value = MagicMock(model_name="test-model")

            components = ReviewServiceFactory.create_gitlab_components(test_settings)

            assert components.context_fetcher is not None
            assert components.model_client is not None
            assert components.comment_publisher is not None
            assert components.prompt_store is not None
            assert components.formatter is not None
            assert components.metrics_aggregator is not None

    def test_create_gitlab_components_loads_prompt_store(self, test_settings) -> None:
        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
            patch("ai_code_reviewer.review.factory.PromptStore") as mock_store_class,
        ):
            mock_create_client.return_value = MagicMock(model_name="test-model")
            mock_store = MagicMock()
            mock_store_class.return_value = mock_store

            ReviewServiceFactory.create_gitlab_components(test_settings)

            mock_store.load_all.assert_called_once()

    def test_create_gitlab_components_uses_settings_values(self, test_settings) -> None:
        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient") as mock_http_class,
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
        ):
            mock_create_client.return_value = MagicMock(model_name="test-model")

            ReviewServiceFactory.create_gitlab_components(test_settings)

            mock_http_class.assert_called_once_with(
                base_url=test_settings.gitlab_url,
                token=test_settings.gitlab_token.get_secret_value(),
            )

    def test_create_gitlab_orchestrator_returns_orchestrator_and_components(
        self, test_settings
    ) -> None:
        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
        ):
            mock_create_client.return_value = MagicMock(model_name="test-model")

            orchestrator, components = ReviewServiceFactory.create_gitlab_orchestrator(
                test_settings
            )

            assert orchestrator is not None
            assert isinstance(components, ReviewServiceComponents)

    def test_create_gitlab_orchestrator_wires_components_to_orchestrator(
        self, test_settings
    ) -> None:
        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
            patch("ai_code_reviewer.review.factory.ReviewOrchestrator") as mock_orchestrator_class,
        ):
            mock_create_client.return_value = MagicMock(model_name="test-model")

            ReviewServiceFactory.create_gitlab_orchestrator(test_settings)

            mock_orchestrator_class.assert_called_once()
            call_kwargs = mock_orchestrator_class.call_args.kwargs
            assert "context_fetcher" in call_kwargs
            assert "model_client" in call_kwargs
            assert "comment_publisher" in call_kwargs
            assert "prompt_store" in call_kwargs
            assert "formatter" in call_kwargs
            assert "metrics_aggregator" in call_kwargs

    @pytest.mark.asyncio
    async def test_create_and_run_gitlab_review_creates_orchestrator_and_runs(
        self, test_settings
    ) -> None:
        from datetime import datetime

        from ai_code_reviewer.schemas.review import ReviewRun, ReviewRunStatus, ReviewTrigger

        request = ReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
            project_path="test/repo",
            action="open",
            sha="abc123",
            source_branch="feature",
            target_branch="main",
            title="Test MR",
            author_username="test",
            force=False,
        )

        mock_run = ReviewRun(
            run_id="test_run",
            mr_iid=456,
            project_id=123,
            mr_sha="abc1234",
            status=ReviewRunStatus.COMPLETED,
            trigger=ReviewTrigger.WEBHOOK,
            created_at=datetime.now(),
        )

        mock_model_client = MagicMock()
        mock_model_client.model_name = "test-model"
        mock_model_client.close = AsyncMock()

        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
            patch("ai_code_reviewer.review.factory.ReviewOrchestrator") as mock_orchestrator_class,
        ):
            mock_create_client.return_value = mock_model_client
            mock_orchestrator = MagicMock()
            mock_orchestrator.review = AsyncMock(return_value=mock_run)
            mock_orchestrator_class.return_value = mock_orchestrator

            result = await ReviewServiceFactory.create_and_run_gitlab_review(
                request,
                test_settings,
            )

            assert result is mock_run
            mock_orchestrator.review.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_create_and_run_gitlab_review_closes_components_on_success(
        self, test_settings
    ) -> None:
        from datetime import datetime

        from ai_code_reviewer.schemas.review import ReviewRun, ReviewRunStatus, ReviewTrigger

        request = ReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
            project_path="test/repo",
            action="open",
            sha="abc123",
            source_branch="feature",
            target_branch="main",
            title="Test MR",
            author_username="test",
            force=False,
        )

        mock_run = ReviewRun(
            run_id="test_run",
            mr_iid=456,
            project_id=123,
            mr_sha="abc1234",
            status=ReviewRunStatus.COMPLETED,
            trigger=ReviewTrigger.WEBHOOK,
            created_at=datetime.now(),
        )

        mock_context_fetcher = MagicMock()
        mock_context_fetcher.close = AsyncMock()

        mock_model_client = MagicMock()
        mock_model_client.model_name = "test-model"
        mock_model_client.close = AsyncMock()

        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
            patch("ai_code_reviewer.review.factory.GitLabContextFetcher") as mock_fetcher_class,
            patch("ai_code_reviewer.review.factory.ReviewOrchestrator") as mock_orchestrator_class,
        ):
            mock_create_client.return_value = mock_model_client
            mock_fetcher_class.return_value = mock_context_fetcher
            mock_orchestrator = MagicMock()
            mock_orchestrator.review = AsyncMock(return_value=mock_run)
            mock_orchestrator_class.return_value = mock_orchestrator

            await ReviewServiceFactory.create_and_run_gitlab_review(
                request,
                test_settings,
            )

            mock_context_fetcher.close.assert_called_once()
            mock_model_client.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_and_run_gitlab_review_closes_components_on_error(
        self, test_settings
    ) -> None:
        request = ReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
            project_path="test/repo",
            action="open",
            sha="abc123",
            source_branch="feature",
            target_branch="main",
            title="Test MR",
            author_username="test",
            force=False,
        )

        mock_context_fetcher = MagicMock()
        mock_context_fetcher.close = AsyncMock()

        mock_model_client = MagicMock()
        mock_model_client.model_name = "test-model"
        mock_model_client.close = AsyncMock()

        with (
            patch("ai_code_reviewer.review.factory.GitLabHTTPClient"),
            patch("ai_code_reviewer.review.factory.create_model_client") as mock_create_client,
            patch("ai_code_reviewer.review.factory.GitLabContextFetcher") as mock_fetcher_class,
            patch("ai_code_reviewer.review.factory.ReviewOrchestrator") as mock_orchestrator_class,
        ):
            mock_create_client.return_value = mock_model_client
            mock_fetcher_class.return_value = mock_context_fetcher
            mock_orchestrator = MagicMock()
            mock_orchestrator.review = AsyncMock(side_effect=RuntimeError("Test error"))
            mock_orchestrator_class.return_value = mock_orchestrator

            with pytest.raises(RuntimeError):
                await ReviewServiceFactory.create_and_run_gitlab_review(
                    request,
                    test_settings,
                )

            mock_context_fetcher.close.assert_called_once()
            mock_model_client.close.assert_called_once()


class TestScheduleReview:
    @pytest.mark.asyncio
    async def test_schedule_review_calls_factory(self) -> None:
        from datetime import datetime

        from ai_code_reviewer.review.factory import schedule_review
        from ai_code_reviewer.schemas.review import ReviewRun, ReviewRunStatus, ReviewTrigger

        request = ReviewRequest(
            platform="gitlab",
            project_id=123,
            mr_iid=456,
            project_path="test/repo",
            action="open",
            sha="abc123",
            source_branch="feature",
            target_branch="main",
            title="Test MR",
            author_username="test",
            force=False,
        )

        mock_run = ReviewRun(
            run_id="test_run",
            mr_iid=456,
            project_id=123,
            mr_sha="abc1234",
            status=ReviewRunStatus.COMPLETED,
            trigger=ReviewTrigger.WEBHOOK,
            created_at=datetime.now(),
        )

        with patch.object(
            ReviewServiceFactory,
            "create_and_run_gitlab_review",
            new=AsyncMock(return_value=mock_run),
        ) as mock_create_and_run:
            await schedule_review(request)

            mock_create_and_run.assert_called_once_with(request)

    @pytest.mark.asyncio
    async def test_schedule_review_github_calls_create_and_run_github_review(
        self,
    ) -> None:
        from ai_code_reviewer.review.factory import schedule_review

        request = ReviewRequest(
            platform="github",
            project_id=200,
            mr_iid=10,
            project_path="org/repo",
            action="opened",
            sha="abc123",
            source_branch="feature",
            target_branch="main",
            title="PR",
            author_username="dev",
            force=False,
        )

        with patch.object(
            ReviewServiceFactory,
            "create_and_run_github_review",
            new=AsyncMock(),
        ) as mock_github:
            await schedule_review(request)
            mock_github.assert_called_once_with(request)
