# pylint: disable=missing-function-docstring,too-few-public-methods

from pathlib import Path
from typing import Any, Protocol

import yaml


class FileReader(Protocol):
    def read_yaml(self, path: Path) -> dict[str, Any]: ...  # pragma: no cover
    def glob(self, pattern: str, base: Path) -> list[Path]: ...  # pragma: no cover


class YamlFileReader:
    def read_yaml(self, path: Path) -> dict[str, Any]:
        with path.open("r", encoding="utf-8") as f:
            result = yaml.safe_load(f)
            return result if result is not None else {}

    def glob(self, pattern: str, base: Path) -> list[Path]:
        return list(base.glob(pattern))


class InMemoryFileReader:
    def __init__(self, files: dict[str, dict[str, Any]]) -> None:
        self._files = files

    def read_yaml(self, path: Path) -> dict[str, Any]:
        key = str(path)
        if key not in self._files:
            raise FileNotFoundError(f"File not found: {path}")
        return self._files[key]

    def glob(self, pattern: str, base: Path) -> list[Path]:
        return [Path(p) for p in self._files if str(base) in p and Path(p).match(pattern)]
