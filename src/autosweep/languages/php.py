"""PHP language plugin — phpstan, php-cs-fixer, composer audit, phpunit."""

from __future__ import annotations

import json
import logging
import re
import subprocess
from pathlib import Path

from autosweep.core.metrics import MetricSnapshot
from autosweep.languages.base import LanguagePlugin, RunResult, Tool

log = logging.getLogger(__name__)

PHP_MARKERS = ["composer.json"]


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


class PHPPlugin(LanguagePlugin):
    def __init__(self) -> None:
        self._exploit_runner: object | None = None  # ExploitRunner, lazily imported

    @property
    def name(self) -> str:
        return "php"

    def detect(self, path: Path) -> bool:
        for marker in PHP_MARKERS:
            if (path / marker).exists():
                return True
        # Check for .php or .module files (Drupal modules use .module extension)
        if any(path.glob("*.php")) or any(path.glob("*.module")):
            return True
        # Check src/ and app/ subdirectories
        for subdir in ("src", "app", "lib"):
            if any((path / subdir).rglob("*.php")) if (path / subdir).exists() else False:
                return True
        return False

    def get_tools(self) -> list[Tool]:
        return [
            Tool("phpstan", ["phpstan", "analyse", "--error-format=json", "--no-progress"],
                 ["composer", "require", "--dev", "phpstan/phpstan"]),
            Tool("php-cs-fixer", ["php-cs-fixer", "fix", "--dry-run", "--diff"],
                 ["composer", "require", "--dev", "friendsofphp/php-cs-fixer"]),
            Tool("composer-audit", ["composer", "audit", "--format=json"],
                 None),  # composer audit is built-in
        ]

    def install_tools(self, path: Path) -> None:
        for tool in self.get_tools():
            if not _is_tool_available(tool.name) and tool.install_command:
                log.info("Installing %s...", tool.name)
                _run(tool.install_command, cwd=path)

    def run_tests(self, path: Path) -> RunResult:
        # Try vendor/bin/phpunit first, then global phpunit
        phpunit_cmd = None
        if (path / "vendor" / "bin" / "phpunit").exists():
            phpunit_cmd = [str(path / "vendor" / "bin" / "phpunit")]
        elif _is_tool_available("phpunit"):
            phpunit_cmd = ["phpunit"]
        else:
            return RunResult(passed=True, output="phpunit not found, skipping")

        result = _run(phpunit_cmd, cwd=path, timeout=300)
        passed = result.returncode == 0
        total, failed, errors = 0, 0, 0

        for line in result.stdout.splitlines():
            # "OK (5 tests, 10 assertions)"
            ok_match = re.search(r"OK \((\d+) tests?", line)
            if ok_match:
                total = int(ok_match.group(1))

            # "Tests: 8, Assertions: 15, Failures: 2, Errors: 1."
            fail_match = re.search(r"Tests:\s*(\d+)", line)
            if fail_match:
                total = int(fail_match.group(1))
            f_match = re.search(r"Failures:\s*(\d+)", line)
            if f_match:
                failed = int(f_match.group(1))
            e_match = re.search(r"Errors:\s*(\d+)", line)
            if e_match:
                errors = int(e_match.group(1))

        return RunResult(
            passed=passed,
            total=total,
            failed=failed,
            errors=errors,
            output=result.stdout + result.stderr,
        )

    def run_scanners(self, path: Path) -> MetricSnapshot:
        snapshot = MetricSnapshot()
        snapshot.values.update(self._run_phpstan(path))
        snapshot.values.update(self._run_composer_audit(path))
        snapshot.values.update(self._run_exploits(path))
        return snapshot

    def _run_exploits(self, path: Path) -> dict[str, int]:
        """Run exploit tests against a live Drupal instance. Optional."""
        try:
            from autosweep.exploit.runner import ExploitRunner
        except ImportError:
            return {}

        if self._exploit_runner is None:
            runner = ExploitRunner(path)
            if not runner.setup():
                return {}
            self._exploit_runner = runner
        return self._exploit_runner.run_exploits().counts  # type: ignore[union-attr]

    def cleanup(self) -> None:
        """Teardown exploit environment if active."""
        if self._exploit_runner is not None:
            self._exploit_runner.teardown()  # type: ignore[union-attr]
            self._exploit_runner = None

    def _run_phpstan(self, path: Path) -> dict[str, int]:
        if not _is_tool_available("phpstan"):
            return {}
        result = _run(["phpstan", "analyse", "--error-format=json", "--no-progress"], cwd=path)
        try:
            data = json.loads(result.stdout) if result.stdout.strip() else {}
        except json.JSONDecodeError:
            log.warning("Failed to parse phpstan JSON output")
            return {}

        file_errors = data.get("totals", {}).get("file_errors", 0)
        return {"phpstan_errors": file_errors}

    def _run_composer_audit(self, path: Path) -> dict[str, int]:
        if not _is_tool_available("composer"):
            return {}
        result = _run(["composer", "audit", "--format=json"], cwd=path)
        try:
            data = json.loads(result.stdout) if result.stdout.strip() else {}
        except json.JSONDecodeError:
            log.warning("Failed to parse composer audit JSON output")
            return {}

        advisories = data.get("advisories", {})
        high, medium, low = 0, 0, 0
        for _pkg, advs in advisories.items():
            for adv in advs:
                severity = adv.get("severity", "").lower()
                if severity == "high":
                    high += 1
                elif severity == "medium":
                    medium += 1
                else:
                    low += 1

        return {
            "composer_audit_high": high,
            "composer_audit_medium": medium,
            "composer_audit_low": low,
        }
