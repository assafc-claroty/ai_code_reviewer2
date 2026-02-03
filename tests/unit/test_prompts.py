"""Tests for prompt store and assembler."""

from datetime import UTC
from pathlib import Path

import pytest

from ai_code_reviewer.prompts.assembler import PromptAssembler
from ai_code_reviewer.prompts.store import PromptNotFoundError, PromptStore
from ai_code_reviewer.schemas.context import (
    ContextArtifact,
    DiffContext,
    FileContext,
    MRMetadataContext,
    RelatedContext,
    RepoContext,
)
from ai_code_reviewer.schemas.prompts import PromptConfig


class TestPromptStore:
    """Tests for PromptStore."""

    def test_load_all_from_directory(self, temp_prompts_dir: Path) -> None:
        """Test loading prompts from directory."""
        store = PromptStore(temp_prompts_dir)
        store.load_all()

        # Should have loaded the test prompts
        versions = store.list_prompts()
        assert len(versions) >= 2

        # Check specific prompts exist
        assert store.has_prompt("global_base")
        assert store.has_prompt("lang_python")

    def test_get_prompt_returns_config(self, temp_prompts_dir: Path) -> None:
        """Test getting a specific prompt."""
        store = PromptStore(temp_prompts_dir)
        store.load_all()

        config = store.get_prompt("global_base")

        assert isinstance(config, PromptConfig)
        assert config.id == "global_base"
        assert config.type == "base"
        assert config.version == "1.0"

    def test_get_prompt_not_found_raises(self, temp_prompts_dir: Path) -> None:
        """Test that getting non-existent prompt raises error."""
        store = PromptStore(temp_prompts_dir)
        store.load_all()

        with pytest.raises(PromptNotFoundError) as exc_info:
            store.get_prompt("nonexistent")

        assert "nonexistent" in str(exc_info.value)

    def test_get_language_prompt(self, temp_prompts_dir: Path) -> None:
        """Test getting language-specific prompt."""
        store = PromptStore(temp_prompts_dir)
        store.load_all()

        config = store.get_language_prompt("python")

        assert config is not None
        assert config.id == "lang_python"
        assert config.language == "python"

    def test_get_language_prompt_not_found_returns_none(self, temp_prompts_dir: Path) -> None:
        """Test that missing language prompt returns None."""
        store = PromptStore(temp_prompts_dir)
        store.load_all()

        config = store.get_language_prompt("cobol")

        assert config is None

    def test_list_prompts_by_type(self, temp_prompts_dir: Path) -> None:
        """Test filtering prompts by type."""
        store = PromptStore(temp_prompts_dir)
        store.load_all()

        base_prompts = store.list_prompts(prompt_type="base")
        lang_prompts = store.list_prompts(prompt_type="language")

        assert len(base_prompts) >= 1
        assert all(p.type == "base" for p in base_prompts)

        assert len(lang_prompts) >= 1
        assert all(p.type == "language" for p in lang_prompts)

    def test_reload_prompts(self, temp_prompts_dir: Path) -> None:
        """Test reloading prompts."""
        store = PromptStore(temp_prompts_dir)
        store.load_all()

        initial_count = len(store.list_prompts())

        store.reload()

        assert len(store.list_prompts()) == initial_count


class TestPromptAssembler:
    """Tests for PromptAssembler."""

    @pytest.fixture
    def assembler(self, temp_prompts_dir: Path) -> PromptAssembler:
        """Create assembler with test prompts."""
        from ai_code_reviewer.prompts.hierarchy import PromptHierarchyResolver
        from ai_code_reviewer.prompts.parameters import PromptParameterMerger
        from ai_code_reviewer.prompts.renderer import PromptTemplateRenderer

        store = PromptStore(temp_prompts_dir)
        store.load_all()

        resolver = PromptHierarchyResolver(store)
        renderer = PromptTemplateRenderer()
        merger = PromptParameterMerger()

        return PromptAssembler(store, resolver, renderer, merger)

    @pytest.fixture
    def sample_context(self, sample_file_context: FileContext) -> ContextArtifact:
        """Create sample context artifact."""
        from datetime import datetime

        return ContextArtifact(
            artifact_id="test_ctx",
            run_id="test_run",
            created_at=datetime.now(UTC),
            mr_metadata=MRMetadataContext(
                title="Test MR",
                description="Test description",
                author="tester",
                source_branch="feature/test",
                target_branch="main",
                labels=[],
            ),
            diff_context=DiffContext(
                changed_files=[sample_file_context],
                total_additions=10,
                total_deletions=5,
                total_files=1,
            ),
            repo_context=RepoContext(
                readme="# Test Project",
                contributing=None,
                style_guides=[],
                architecture_docs=[],
            ),
            related_context=RelatedContext(
                imports=[],
                tests=[],
                interfaces=[],
                models=[],
            ),
            total_tokens=1000,
            summarization_applied=False,
        )

    def test_assemble_file_review_prompt(
        self,
        assembler: PromptAssembler,
        sample_file_context: FileContext,
        sample_context: ContextArtifact,
    ) -> None:
        """Test assembling a file review prompt."""
        prompt = assembler.assemble_file_review_prompt(
            file_context=sample_file_context,
            context_artifact=sample_context,
        )

        # Check system prompt contains base and language content
        assert "code review" in prompt.system_prompt.lower()
        assert "python" in prompt.system_prompt.lower()

        # Check user prompt contains context
        assert sample_file_context.path in prompt.user_prompt
        assert "Test MR" in prompt.user_prompt

        # Check parameters
        assert prompt.parameters.temperature == 0.1

        # Check versions tracked
        assert "global_base" in prompt.prompt_versions
        assert "lang_python" in prompt.prompt_versions

    def test_assemble_synthesis_prompt(
        self,
        assembler: PromptAssembler,
        sample_context: ContextArtifact,
    ) -> None:
        """Test assembling a synthesis prompt."""
        file_findings = [
            {
                "file_path": "test.py",
                "findings": [
                    {
                        "severity": "medium",
                        "category": "security",
                        "message": "Test finding",
                        "line_start": 1,
                        "line_end": 1,
                    }
                ],
            }
        ]

        prompt = assembler.assemble_synthesis_prompt(
            context_artifact=sample_context,
            file_findings=file_findings,
        )

        # Check prompt contains synthesis instructions
        assert (
            "synthesiz" in prompt.system_prompt.lower()
            or "synthesis" in prompt.system_prompt.lower()
        )

        # Check user prompt contains findings
        assert "Test finding" in prompt.user_prompt or "test.py" in prompt.user_prompt
