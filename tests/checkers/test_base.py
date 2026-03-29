"""Tests for checkers/base.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from autosweep.checkers.base import CheckerFinding, SecurityChecker


def test_checker_finding_dataclass():
    finding = CheckerFinding(
        checker="test_checker",
        severity="HIGH",
        category="config",
        file="app/settings.py",
        line=42,
        description="Missing HSTS",
        evidence="SECURE_HSTS_SECONDS not found",
        recommendation="Add SECURE_HSTS_SECONDS = 31536000",
    )
    assert finding.checker == "test_checker"
    assert finding.severity == "HIGH"
    assert finding.category == "config"
    assert finding.file == "app/settings.py"
    assert finding.line == 42
    assert finding.description == "Missing HSTS"
    assert finding.evidence == "SECURE_HSTS_SECONDS not found"
    assert finding.recommendation == "Add SECURE_HSTS_SECONDS = 31536000"


def test_checker_finding_line_none():
    finding = CheckerFinding(
        checker="x",
        severity="LOW",
        category="misc",
        file="f.py",
        line=None,
        description="d",
        evidence="e",
        recommendation="r",
    )
    assert finding.line is None


def test_security_checker_cannot_be_instantiated():
    with pytest.raises(TypeError):
        SecurityChecker()  # type: ignore[abstract]


def test_concrete_checker_works():
    class MyChecker(SecurityChecker):
        @property
        def name(self) -> str:
            return "my_checker"

        @property
        def categories(self) -> list[str]:
            return ["test"]

        def check(self, repo: Path, source_files: dict[str, str]) -> list[CheckerFinding]:
            return []

        def can_auto_fix(self) -> bool:
            return True

    checker = MyChecker()
    assert checker.name == "my_checker"
    assert checker.categories == ["test"]
    assert checker.check(Path("/tmp"), {}) == []
    assert checker.can_auto_fix() is True


def test_partial_implementation_cannot_be_instantiated():
    class IncompleteChecker(SecurityChecker):
        @property
        def name(self) -> str:
            return "incomplete"

        @property
        def categories(self) -> list[str]:
            return []

        # Missing check() and can_auto_fix()

    with pytest.raises(TypeError):
        IncompleteChecker()  # type: ignore[abstract]
