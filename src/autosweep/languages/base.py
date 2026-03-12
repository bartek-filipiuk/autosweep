"""LanguagePlugin interface — base class for all language plugins."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from autosweep.core.metrics import MetricSnapshot


@dataclass
class RunResult:
    """Result of running tests."""

    passed: bool
    total: int = 0
    failed: int = 0
    errors: int = 0
    output: str = ""


@dataclass
class Tool:
    """A scanner/linter tool."""

    name: str
    command: list[str]
    install_command: list[str] | None = None


class LanguagePlugin(ABC):
    """Interface for language-specific functionality."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Language name (e.g. 'python', 'javascript')."""

    @abstractmethod
    def detect(self, path: Path) -> bool:
        """Check if this language is present in the given repo path."""

    @abstractmethod
    def get_tools(self) -> list[Tool]:
        """Return list of available scanner/linter tools."""

    @abstractmethod
    def install_tools(self, path: Path) -> None:
        """Install missing tools for this language."""

    @abstractmethod
    def run_tests(self, path: Path) -> RunResult:
        """Run tests. Returns RunResult."""

    @abstractmethod
    def run_scanners(self, path: Path) -> MetricSnapshot:
        """Run all scanners and return combined metrics."""
