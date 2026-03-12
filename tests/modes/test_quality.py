"""Tests for modes/quality.py."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from autosweep.core.metrics import MetricSnapshot
from autosweep.languages.base import RunResult
from autosweep.modes.quality import run_quality_sweep


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@test.com"],
        cwd=tmp_path, capture_output=True,
    )
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, capture_output=True)
    (tmp_path / "README.md").write_text("# Test")
    subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "commit", "-m", "initial"], cwd=tmp_path, capture_output=True)
    return tmp_path


class TestRunQualitySweep:
    def test_not_git_repo(self, tmp_path: Path):
        plugin = MagicMock()
        llm = MagicMock()
        with pytest.raises(ValueError, match="Not a git repository"):
            run_quality_sweep(tmp_path, plugin, llm)

    def test_runs_and_generates_report(self, git_repo: Path):
        plugin = MagicMock()
        llm = MagicMock()
        plugin.run_scanners.return_value = MetricSnapshot({"errors": 0})
        plugin.run_tests.return_value = RunResult(passed=True)

        history, report_path = run_quality_sweep(git_repo, plugin, llm, budget=1)
        assert report_path is not None
        assert report_path.exists()
        assert history.total_count == 0  # errors=0 so loop exits immediately
