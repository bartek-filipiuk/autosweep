"""LLM interface — base class for LLM providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from autosweep.core.metrics import MetricSnapshot


class LLMError(Exception):
    """Raised when an LLM API call fails after retries."""


@dataclass
class Suggestion:
    """LLM suggestion for which issue to fix next."""

    file: str
    issue: str
    reasoning: str
    priority: int = 0


@dataclass
class Fix:
    """LLM-generated code fix."""

    file: str
    original: str
    replacement: str
    reasoning: str


class LLMProvider(ABC):
    """Interface for LLM providers used in the autoresearch loop."""

    @abstractmethod
    def analyze_issues(
        self,
        files: dict[str, str],
        metrics: MetricSnapshot,
        history: list[str],
    ) -> Suggestion:
        """Analyze code and metrics, suggest which issue to fix next."""

    @abstractmethod
    def generate_fix(
        self,
        file_path: str,
        file_content: str,
        issue: str,
        context: str,
    ) -> Fix:
        """Generate a code fix for a specific issue."""

    def generate_exploit_hypothesis(
        self,
        files: dict[str, str],
        category: str,
        category_description: str,
        past_hypotheses: list[str],
    ) -> dict[str, str] | None:
        """Generate an adversarial exploit hypothesis.

        Returns dict with keys: category, description, exploit_test, file
        or None if no hypothesis for this category.
        """
        return None

    def parse_security_report(self, report_content: str) -> dict:
        """Parse a security audit report into structured JSON data.

        Args:
            report_content: Full markdown content of the security report.

        Returns:
            Dict matching V2ReportData fields (findings, stack, etc.).
        """
        return {}
