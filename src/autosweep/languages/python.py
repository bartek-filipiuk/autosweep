"""Python language plugin — ruff, mypy, bandit, radon, pytest."""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from autosweep.core.metrics import MetricSnapshot
from autosweep.languages.base import LanguagePlugin, RunResult, Tool

log = logging.getLogger(__name__)

PYTHON_MARKERS = ["pyproject.toml", "setup.py", "setup.cfg", "requirements.txt"]


def _run(args: list[str], cwd: Path, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    """Run a subprocess, return result. Never uses shell=True."""
    return subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _is_tool_available(name: str) -> bool:
    """Check if a CLI tool is available on PATH."""
    try:
        subprocess.run([name, "--version"], capture_output=True, timeout=5)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


class PythonPlugin(LanguagePlugin):
    @property
    def name(self) -> str:
        return "python"

    def detect(self, path: Path) -> bool:
        for marker in PYTHON_MARKERS:
            if (path / marker).exists():
                return True
        # Check for .py files in top-level
        return any(path.glob("*.py")) or any(path.glob("src/**/*.py"))

    def get_tools(self) -> list[Tool]:
        return [
            Tool("ruff", ["ruff", "check", "--output-format=json", "."],
                 ["pip", "install", "ruff"]),
            Tool("mypy", ["mypy", "--no-error-summary", "--show-column-numbers", "."],
                 ["pip", "install", "mypy"]),
            Tool("bandit", ["bandit", "-r", "-f", "json", "."],
                 ["pip", "install", "bandit"]),
        ]

    def install_tools(self, path: Path) -> None:
        for tool in self.get_tools():
            if not _is_tool_available(tool.name) and tool.install_command:
                log.info("Installing %s...", tool.name)
                _run(tool.install_command, cwd=path)

    def run_tests(self, path: Path) -> RunResult:
        if not _is_tool_available("pytest"):
            return RunResult(passed=True, output="pytest not found, skipping")

        result = _run(["pytest", "--tb=short", "-q"], cwd=path, timeout=300)

        # Parse pytest output for counts
        passed = result.returncode == 0
        total, failed, errors = 0, 0, 0

        for line in result.stdout.splitlines():
            # Matches lines like "5 passed", "3 failed, 2 passed"
            if "passed" in line or "failed" in line or "error" in line:
                parts = line.split()
                for i, part in enumerate(parts):
                    if part == "passed" and i > 0:
                        total += int(parts[i - 1])
                    elif part == "failed" and i > 0:
                        failed += int(parts[i - 1])
                        total += int(parts[i - 1])
                    elif part == "error" and i > 0:
                        errors += int(parts[i - 1])

        return RunResult(
            passed=passed,
            total=total,
            failed=failed,
            errors=errors,
            output=result.stdout + result.stderr,
        )

    def run_scanners(self, path: Path) -> MetricSnapshot:
        snapshot = MetricSnapshot()

        # Ruff
        snapshot.values.update(self._run_ruff(path))

        # Mypy
        snapshot.values.update(self._run_mypy(path))

        # Bandit
        snapshot.values.update(self._run_bandit(path))

        return snapshot

    def _run_ruff(self, path: Path) -> dict[str, int]:
        if not _is_tool_available("ruff"):
            return {}
        result = _run(["ruff", "check", "--output-format=json", "."], cwd=path)
        try:
            issues = json.loads(result.stdout) if result.stdout.strip() else []
        except json.JSONDecodeError:
            issues = []

        errors = sum(1 for i in issues if i.get("code", "").startswith("E"))
        warnings = len(issues) - errors
        return {"ruff_errors": errors, "ruff_warnings": warnings}

    def _run_mypy(self, path: Path) -> dict[str, int]:
        if not _is_tool_available("mypy"):
            return {}
        result = _run(["mypy", "."], cwd=path)
        # Count "error:" lines in output
        error_count = sum(1 for line in result.stdout.splitlines() if ": error:" in line)
        return {"mypy_errors": error_count}

    def _run_bandit(self, path: Path) -> dict[str, int]:
        if not _is_tool_available("bandit"):
            return {}
        result = _run(["bandit", "-r", "-f", "json", "-q", "."], cwd=path)
        try:
            data = json.loads(result.stdout) if result.stdout.strip() else {}
        except json.JSONDecodeError:
            data = {}

        results = data.get("results", [])
        high = sum(1 for r in results if r.get("issue_severity") == "HIGH")
        medium = sum(1 for r in results if r.get("issue_severity") == "MEDIUM")
        low = sum(1 for r in results if r.get("issue_severity") == "LOW")
        return {"bandit_high": high, "bandit_medium": medium, "bandit_low": low}
