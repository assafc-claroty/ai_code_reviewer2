"""Prompt configuration storage and loading."""

import hashlib
from pathlib import Path
from typing import Any

import structlog
import yaml

from ai_code_reviewer.schemas.prompts import PromptConfig, PromptVersion
from ai_code_reviewer.utils.filesystem import FileReader, YamlFileReader
from ai_code_reviewer.utils.time import SystemTimeProvider, TimeProvider

logger = structlog.get_logger(__name__)


class PromptNotFoundError(Exception):
    """Raised when a prompt is not found."""

    def __init__(self, prompt_id: str, version: str | None = None) -> None:
        self.prompt_id = prompt_id
        self.version = version
        msg = f"Prompt '{prompt_id}' not found"
        if version:
            msg += f" (version {version})"
        super().__init__(msg)


class PromptStore:
    """Loads and manages prompt configurations from YAML files."""

    def __init__(
        self,
        prompts_dir: Path,
        file_reader: FileReader | None = None,
        time_provider: TimeProvider | None = None,
    ) -> None:
        """Initialize prompt store.

        Args:
            prompts_dir: Directory containing prompt YAML files
            file_reader: File reader for loading YAML files (uses default if None)
            time_provider: Time provider for timestamps (uses system time if None)
        """
        self._prompts_dir = prompts_dir
        self._file_reader = file_reader or YamlFileReader()
        self._time_provider = time_provider or SystemTimeProvider()
        self._prompts: dict[str, PromptConfig] = {}
        self._versions: dict[str, PromptVersion] = {}
        self._logger = logger.bind(prompts_dir=str(prompts_dir))

    def load_all(self) -> None:
        """Load all prompts from the prompts directory."""
        if not self._prompts_dir.exists():
            self._logger.warning("Prompts directory does not exist")
            return

        self._logger.info("Loading prompts from directory")

        # Load global prompts
        global_dir = self._prompts_dir / "global"
        if global_dir.exists():
            self._load_directory(global_dir)

        # Load language prompts
        lang_dir = self._prompts_dir / "languages"
        if lang_dir.exists():
            self._load_directory(lang_dir)

        # Load project prompts
        project_dir = self._prompts_dir / "projects"
        if project_dir.exists():
            self._load_directory(project_dir)

        self._logger.info(
            "Loaded prompts",
            total_prompts=len(self._prompts),
            prompt_ids=list(self._prompts.keys()),
        )

    def _load_directory(self, directory: Path) -> None:
        """Load all YAML files from a directory."""
        for yaml_file in self._file_reader.glob("*.yaml", directory):
            try:
                self._load_file(yaml_file)
            except Exception as e:
                self._logger.error(
                    "Failed to load prompt file",
                    file=str(yaml_file),
                    error=str(e),
                )

    def _load_file(self, file_path: Path) -> None:
        """Load a single prompt YAML file."""
        self._logger.debug("Loading prompt file", file=str(file_path))

        data = self._file_reader.read_yaml(file_path)

        if not data:
            self._logger.warning("Empty prompt file", file=str(file_path))
            return

        # Validate and create PromptConfig
        config = PromptConfig.model_validate(data)

        # Compute content hash
        content_hash = self._compute_hash(data)

        # Store the prompt
        self._prompts[config.id] = config

        # Create version record
        self._versions[config.id] = PromptVersion(
            id=config.id,
            version=config.version,
            type=config.type,
            language=config.language,
            content_hash=content_hash,
            created_at=self._time_provider.now(),
            is_active=True,
        )

        self._logger.debug(
            "Loaded prompt",
            prompt_id=config.id,
            version=config.version,
            type=config.type,
        )

    def _compute_hash(self, data: dict[str, Any]) -> str:
        """Compute SHA256 hash of prompt data."""
        content = yaml.dump(data, sort_keys=True)
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def get_prompt(
        self,
        prompt_id: str,
        version: str | None = None,
    ) -> PromptConfig:
        """Get a prompt by ID.

        Args:
            prompt_id: The prompt identifier
            version: Optional specific version (not implemented yet)

        Returns:
            The prompt configuration

        Raises:
            PromptNotFoundError: If prompt not found
        """
        if prompt_id not in self._prompts:
            raise PromptNotFoundError(prompt_id, version)

        prompt = self._prompts[prompt_id]

        if version and prompt.version != version:
            self._logger.warning(
                "Requested version differs from loaded",
                prompt_id=prompt_id,
                requested=version,
                available=prompt.version,
            )

        return prompt

    def get_version(self, prompt_id: str) -> PromptVersion:
        """Get version info for a prompt.

        Args:
            prompt_id: The prompt identifier

        Returns:
            Version information

        Raises:
            PromptNotFoundError: If prompt not found
        """
        if prompt_id not in self._versions:
            raise PromptNotFoundError(prompt_id)
        return self._versions[prompt_id]

    def list_prompts(
        self,
        prompt_type: str | None = None,
        language: str | None = None,
    ) -> list[PromptVersion]:
        """List available prompts.

        Args:
            prompt_type: Filter by prompt type
            language: Filter by language

        Returns:
            List of prompt versions matching filters
        """
        versions = list(self._versions.values())

        if prompt_type:
            versions = [v for v in versions if v.type == prompt_type]

        if language:
            versions = [v for v in versions if v.language == language]

        return versions

    def get_base_prompt(self) -> PromptConfig:
        """Get the global base prompt.

        Returns:
            The base prompt configuration

        Raises:
            PromptNotFoundError: If base prompt not found
        """
        return self.get_prompt("global_base")

    def get_language_prompt(self, language: str) -> PromptConfig | None:
        """Get the prompt for a specific language.

        Args:
            language: The language name (e.g., 'python', 'typescript')

        Returns:
            The language prompt or None if not found
        """
        prompt_id = f"lang_{language}"
        try:
            return self.get_prompt(prompt_id)
        except PromptNotFoundError:
            self._logger.debug("No prompt for language", language=language)
            return None

    def get_project_prompt(self, project_id: str) -> PromptConfig | None:
        """Get the prompt for a specific project.

        Args:
            project_id: The project identifier

        Returns:
            The project prompt or None if not found
        """
        prompt_id = f"project_{project_id}"
        try:
            return self.get_prompt(prompt_id)
        except PromptNotFoundError:
            self._logger.debug("No prompt for project", project_id=project_id)
            return None

    def get_synthesis_prompt(self) -> PromptConfig:
        """Get the synthesis prompt for cross-file analysis.

        Returns:
            The synthesis prompt configuration

        Raises:
            PromptNotFoundError: If synthesis prompt not configured
        """
        return self.get_prompt("global_synthesis")

    def get_summarize_prompt(self) -> PromptConfig:
        """Get the summarize prompt for large file summarization.

        Returns:
            The summarize prompt configuration

        Raises:
            PromptNotFoundError: If summarize prompt not configured
        """
        return self.get_prompt("global_summarize")

    def reload(self) -> None:
        """Reload all prompts from disk."""
        self._prompts.clear()
        self._versions.clear()
        self.load_all()

    @property
    def prompts_dir(self) -> Path:
        """Get the prompts directory path."""
        return self._prompts_dir

    def has_prompt(self, prompt_id: str) -> bool:
        """Check if a prompt exists.

        Args:
            prompt_id: The prompt identifier

        Returns:
            True if prompt exists
        """
        return prompt_id in self._prompts
