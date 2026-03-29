"""Security checker base class."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CheckerFinding:
    """A finding from a security checker module."""

    checker: str  # checker name that produced this
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    category: str  # maps to V2 category
    file: str  # file path where issue found
    line: int | None  # line number, if available
    description: str  # what the issue is
    evidence: str  # code snippet or pattern found
    recommendation: str  # suggested fix


class SecurityChecker(ABC):
    """Base class for security checker modules.

    Checkers analyze source code for specific security patterns.
    Unlike LanguagePlugins (which run external tools like ruff/mypy),
    checkers perform targeted security analysis independent of language tooling.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique identifier for this checker."""

    @property
    @abstractmethod
    def categories(self) -> list[str]:
        """V2 categories this checker covers."""

    @abstractmethod
    def check(self, repo: Path, source_files: dict[str, str]) -> list[CheckerFinding]:
        """Run security checks on the given source files.

        Args:
            repo: Path to the repository root.
            source_files: Dict mapping relative file paths to their content.

        Returns:
            List of findings. Empty list if no issues found.
        """

    @abstractmethod
    def can_auto_fix(self) -> bool:
        """Whether this checker's findings can be auto-fixed."""
