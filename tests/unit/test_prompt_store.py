from datetime import UTC, datetime
from pathlib import Path

import pytest

from ai_code_reviewer.prompts.store import PromptNotFoundError, PromptStore
from ai_code_reviewer.utils.filesystem import InMemoryFileReader
from ai_code_reviewer.utils.time import FixedTimeProvider


class TestPromptStore:
    @pytest.fixture
    def fixed_time(self) -> datetime:
        return datetime(2024, 1, 1, 12, 0, 0, tzinfo=UTC)

    @pytest.fixture
    def time_provider(self, fixed_time: datetime) -> FixedTimeProvider:
        return FixedTimeProvider(fixed_time)

    @pytest.fixture
    def sample_prompts(self) -> dict[str, dict]:
        return {
            "prompts/global/base.yaml": {
                "id": "global_base",
                "version": "1.0",
                "type": "base",
                "language": None,
                "system_prompt": "Review code carefully",
                "parameters": {},
            },
            "prompts/languages/python.yaml": {
                "id": "lang_python",
                "version": "1.0",
                "type": "language",
                "language": "python",
                "system_prompt": "Check Python style",
                "parameters": {},
            },
            "prompts/global/synthesis.yaml": {
                "id": "global_synthesis",
                "version": "1.0",
                "type": "synthesis",
                "language": None,
                "system_prompt": "Synthesize findings",
                "parameters": {},
            },
        }

    @pytest.fixture
    def file_reader(self, sample_prompts: dict[str, dict]) -> InMemoryFileReader:
        return InMemoryFileReader(sample_prompts)

    @pytest.fixture
    def prompt_store(
        self,
        file_reader: InMemoryFileReader,
        time_provider: FixedTimeProvider,
    ) -> PromptStore:
        return PromptStore(
            prompts_dir=Path("prompts"),
            file_reader=file_reader,
            time_provider=time_provider,
        )

    def test_load_all_loads_prompts(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        assert prompt_store.has_prompt("global_base")
        assert prompt_store.has_prompt("lang_python")
        assert prompt_store.has_prompt("global_synthesis")

    def test_get_prompt_returns_config(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        config = prompt_store.get_prompt("global_base")

        assert config.id == "global_base"
        assert config.version == "1.0"
        assert config.type == "base"
        assert config.system_prompt == "Review code carefully"

    def test_get_prompt_raises_not_found_error(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        with pytest.raises(PromptNotFoundError) as exc_info:
            prompt_store.get_prompt("nonexistent")

        assert exc_info.value.prompt_id == "nonexistent"
        assert "not found" in str(exc_info.value)

    def test_get_version_returns_version_info(
        self,
        prompt_store: PromptStore,
        fixed_time: datetime,
    ) -> None:
        prompt_store.load_all()

        version = prompt_store.get_version("global_base")

        assert version.id == "global_base"
        assert version.version == "1.0"
        assert version.type == "base"
        assert version.created_at == fixed_time
        assert version.is_active is True

    def test_get_version_raises_not_found_error(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        with pytest.raises(PromptNotFoundError):
            prompt_store.get_version("nonexistent")

    def test_list_prompts_returns_all(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        versions = prompt_store.list_prompts()

        assert len(versions) == 3

    def test_list_prompts_filters_by_type(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        versions = prompt_store.list_prompts(prompt_type="language")

        assert len(versions) == 1
        assert versions[0].id == "lang_python"

    def test_list_prompts_filters_by_language(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        versions = prompt_store.list_prompts(language="python")

        assert len(versions) == 1
        assert versions[0].id == "lang_python"

    def test_get_base_prompt(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        config = prompt_store.get_base_prompt()

        assert config.id == "global_base"

    def test_get_language_prompt_returns_config(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        config = prompt_store.get_language_prompt("python")

        assert config is not None
        assert config.id == "lang_python"

    def test_get_language_prompt_returns_none_for_missing(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        config = prompt_store.get_language_prompt("rust")

        assert config is None

    def test_get_project_prompt_returns_none_for_missing(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        config = prompt_store.get_project_prompt("test-project")

        assert config is None

    def test_get_synthesis_prompt(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        config = prompt_store.get_synthesis_prompt()

        assert config.id == "global_synthesis"

    def test_has_prompt_returns_true_for_existing(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        assert prompt_store.has_prompt("global_base") is True

    def test_has_prompt_returns_false_for_missing(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        assert prompt_store.has_prompt("nonexistent") is False

    def test_reload_clears_and_reloads(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()
        assert prompt_store.has_prompt("global_base")

        prompt_store.reload()

        assert prompt_store.has_prompt("global_base")

    def test_prompts_dir_property(
        self,
        prompt_store: PromptStore,
    ) -> None:
        assert prompt_store.prompts_dir == Path("prompts")

    def test_load_all_handles_empty_file(
        self,
        time_provider: FixedTimeProvider,
    ) -> None:
        file_reader = InMemoryFileReader(
            {
                "prompts/global/empty.yaml": {},
            }
        )
        store = PromptStore(
            prompts_dir=Path("prompts"),
            file_reader=file_reader,
            time_provider=time_provider,
        )

        store.load_all()

        assert not store.has_prompt("empty")

    def test_load_all_handles_invalid_yaml(
        self,
        time_provider: FixedTimeProvider,
    ) -> None:
        file_reader = InMemoryFileReader(
            {
                "prompts/global/invalid.yaml": {
                    "id": "invalid",
                },
            }
        )
        store = PromptStore(
            prompts_dir=Path("prompts"),
            file_reader=file_reader,
            time_provider=time_provider,
        )

        store.load_all()

        assert not store.has_prompt("invalid")

    def test_content_hash_computed_correctly(
        self,
        prompt_store: PromptStore,
    ) -> None:
        prompt_store.load_all()

        version1 = prompt_store.get_version("global_base")
        version2 = prompt_store.get_version("lang_python")

        assert version1.content_hash != version2.content_hash
        assert len(version1.content_hash) == 16
