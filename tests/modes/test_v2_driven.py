"""Tests for modes/v2_driven.py — V2-driven security sweep."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from autosweep.checkers.base import CheckerFinding
from autosweep.modes.security import SecurityReport
from autosweep.modes.v2_driven import (
    _print_action_plan,
    _print_findings_summary,
    _run_checkers,
    run_v2_driven_sweep,
)
from autosweep.v2.actions import V2Action, V2ActionPlan
from autosweep.v2.parser import V2Finding, V2ReportData


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@t.com"], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True)
    (tmp_path / "README.md").write_text("# Test")
    subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True)
    return tmp_path


_DEFAULT_FINDINGS_RAW = [
    {
        "id": "F1",
        "title": "SQL Injection",
        "severity": "CRITICAL",
        "category": "injection",
        "file": "app/search.py",
        "line": 42,
        "evidence": "raw SQL",
        "exploit_steps": ["send payload"],
        "recommendation": "use parameterized queries",
        "test_coverage": "untested",
    },
]


def _make_llm(findings_raw: list[dict] | None = None) -> MagicMock:
    llm = MagicMock()
    raw = {
        "stack": "Python / FastAPI",
        "test_quality": "ADEQUATE",
        "score": 65,
        "findings": _DEFAULT_FINDINGS_RAW if findings_raw is None else findings_raw,
    }
    llm.parse_security_report.return_value = raw
    llm.generate_exploit_hypothesis.return_value = None
    return llm


def _make_plugin() -> MagicMock:
    plugin = MagicMock()
    plugin.name = "python"
    return plugin


class TestRunV2DrivenSweep:
    def test_not_git_repo(self, tmp_path: Path):
        plugin = _make_plugin()
        llm = _make_llm()
        report = tmp_path / "report.md"
        report.write_text("# Audit")

        with pytest.raises(ValueError, match="Not a git repository"):
            run_v2_driven_sweep(tmp_path, plugin, llm, report)

    def test_empty_findings_returns_early(self, git_repo: Path, monkeypatch):
        monkeypatch.setattr("click.confirm", lambda *a, **kw: True)
        plugin = _make_plugin()
        llm = _make_llm(findings_raw=[])
        report = git_repo / "report.md"
        report.write_text("# Audit\nNothing found.")

        history, report_path, sec_report, checker_findings = run_v2_driven_sweep(
            git_repo, plugin, llm, report,
        )

        assert history is None
        assert report_path is None
        assert sec_report.findings == []
        assert checker_findings == []

    def test_user_abort_returns_empty(self, git_repo: Path, monkeypatch):
        monkeypatch.setattr("click.confirm", lambda *a, **kw: False)
        plugin = _make_plugin()
        llm = _make_llm()
        report = git_repo / "report.md"
        report.write_text("# Audit\nSome findings.")

        history, report_path, sec_report, checker_findings = run_v2_driven_sweep(
            git_repo, plugin, llm, report,
        )

        assert history is None
        assert report_path is None
        assert sec_report.findings == []
        assert checker_findings == []

    def test_valid_report_produces_results(self, git_repo: Path, monkeypatch):
        monkeypatch.setattr("click.confirm", lambda *a, **kw: True)
        plugin = _make_plugin()
        llm = _make_llm()
        report = git_repo / "report.md"
        report.write_text("# Audit\nFindings here.")

        history, report_path, sec_report, checker_findings = run_v2_driven_sweep(
            git_repo, plugin, llm, report,
        )

        assert report_path is not None
        assert report_path.exists()
        # Should have generated a report file
        content = report_path.read_text()
        assert "V2-Driven Security Report" in content

    def test_report_contains_findings_count(self, git_repo: Path, monkeypatch):
        monkeypatch.setattr("click.confirm", lambda *a, **kw: True)
        plugin = _make_plugin()
        llm = _make_llm()
        report = git_repo / "report.md"
        report.write_text("# Audit\nFindings here.")

        _, report_path, _, _ = run_v2_driven_sweep(
            git_repo, plugin, llm, report,
        )

        content = report_path.read_text()
        assert "Findings parsed" in content


class TestPrintFindingsSummary:
    def test_does_not_crash(self):
        """_print_findings_summary should not crash with valid data."""
        v2_data = V2ReportData(
            stack="Python",
            test_quality="ADEQUATE",
            score=65,
            findings=[
                V2Finding(
                    id="F1", title="SQL Injection", severity="CRITICAL",
                    category="injection", file="app.py", line=42,
                ),
            ],
        )
        # Should not raise
        _print_findings_summary(v2_data)

    def test_handles_no_line(self):
        """Should not crash when line is None."""
        v2_data = V2ReportData(
            findings=[
                V2Finding(
                    id="F1", title="Info Leak", severity="LOW",
                    category="exposure", file="app.py",
                ),
            ],
        )
        _print_findings_summary(v2_data)

    def test_handles_empty_stack(self):
        """Should show 'unknown stack' when stack is empty."""
        v2_data = V2ReportData(
            findings=[
                V2Finding(
                    id="F1", title="Test", severity="MEDIUM",
                    category="auth", file="app.py",
                ),
            ],
        )
        _print_findings_summary(v2_data)


class TestPrintActionPlan:
    def test_does_not_crash(self):
        """_print_action_plan should not crash with valid plan."""
        plan = V2ActionPlan(
            actions=[
                V2Action(
                    finding_id="F1", action_type="run_checker",
                    description="Run checker", module="security_headers",
                    priority=1,
                ),
                V2Action(
                    finding_id="F2", action_type="manual_review",
                    description="Manual review needed", module="none",
                    priority=4,
                ),
            ],
            estimated_budget=5,
        )
        _print_action_plan(plan)

    def test_handles_gaps(self):
        """Should not crash with new_modules_needed."""
        plan = V2ActionPlan(
            actions=[],
            new_modules_needed=["rate-limit", "config"],
        )
        _print_action_plan(plan)


class TestRunCheckers:
    def test_runs_checkers_from_plan(self, git_repo: Path):
        """_run_checkers should run checkers referenced in the plan."""
        # Create a Python file so checker has something to scan
        (git_repo / "settings.py").write_text("# Django settings\nDEBUG = True\n")

        plan = V2ActionPlan(actions=[
            V2Action(
                finding_id="F1", action_type="run_checker",
                description="Run checker", module="security_headers",
                priority=2,
            ),
        ])
        v2_data = V2ReportData(findings=[])

        # Mock the checker to return a finding
        mock_checker = MagicMock()
        mock_checker.name = "security_headers"
        mock_checker.check.return_value = [
            CheckerFinding(
                checker="security_headers",
                severity="MEDIUM",
                category="config",
                file="settings.py",
                line=None,
                description="Missing HSTS",
                evidence="no HSTS setting",
                recommendation="Add HSTS",
            ),
        ]

        with patch("autosweep.modes.v2_driven.get_checker_by_name", return_value=mock_checker):
            findings = _run_checkers(git_repo, plan, v2_data)

        assert len(findings) == 1
        assert findings[0].checker == "security_headers"

    def test_skips_missing_checker(self, git_repo: Path):
        """_run_checkers should skip checkers not found in registry."""
        plan = V2ActionPlan(actions=[
            V2Action(
                finding_id="F1", action_type="run_checker",
                description="Run checker", module="nonexistent_checker",
                priority=2,
            ),
        ])
        v2_data = V2ReportData(findings=[])

        with patch("autosweep.modes.v2_driven.get_checker_by_name", return_value=None):
            findings = _run_checkers(git_repo, plan, v2_data)

        assert findings == []

    def test_no_checker_actions_returns_empty(self, git_repo: Path):
        """_run_checkers with no checker actions returns empty list."""
        plan = V2ActionPlan(actions=[
            V2Action(
                finding_id="F1", action_type="generate_test",
                description="Generate test", module="adversarial",
                priority=2,
            ),
        ])
        v2_data = V2ReportData(findings=[])

        findings = _run_checkers(git_repo, plan, v2_data)
        assert findings == []
