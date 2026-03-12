"""Tests for modes/security.py — TDD red phase."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from autosweep.core.metrics import MetricSnapshot
from autosweep.languages.base import RunResult
from autosweep.llm.base import Fix, Suggestion
from autosweep.modes.security import (
    ATTACK_CATEGORIES,
    SecurityFinding,
    SecurityReport,
    run_security_sweep,
)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "config", "user.email", "t@t.com"], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, capture_output=True)
    (tmp_path / "README.md").write_text("# Test")
    subprocess.run(["git", "add", "."], cwd=tmp_path, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, capture_output=True)
    return tmp_path


class TestSecurityFinding:
    def test_creation(self):
        f = SecurityFinding(
            severity="HIGH",
            category="injection",
            file="app.py",
            description="SQL injection via user input",
            status="fixed",
        )
        assert f.severity == "HIGH"
        assert f.category == "injection"
        assert f.status == "fixed"

    def test_manual_review_status(self):
        f = SecurityFinding(
            severity="HIGH",
            category="auth_bypass",
            file="auth.py",
            description="Possible auth bypass",
            status="manual_review",
        )
        assert f.status == "manual_review"


class TestSecurityReport:
    def test_empty_report(self):
        r = SecurityReport()
        assert r.findings == []
        assert r.hypotheses_tested == 0
        assert r.hypotheses_confirmed == 0
        assert r.regression_tests_added == []

    def test_add_finding(self):
        r = SecurityReport()
        r.findings.append(SecurityFinding(
            severity="HIGH", category="injection", file="x.py",
            description="sqli", status="fixed",
        ))
        assert len(r.findings) == 1

    def test_to_markdown(self):
        r = SecurityReport()
        r.findings.append(SecurityFinding(
            severity="HIGH", category="injection", file="x.py",
            description="SQL injection", status="fixed",
        ))
        r.hypotheses_tested = 3
        r.hypotheses_confirmed = 1
        r.regression_tests_added = ["tests/security/test_sqli.py"]

        md = r.to_markdown()
        assert "## Security Findings" in md
        assert "SQL injection" in md
        assert "HIGH" in md
        assert "3" in md  # hypotheses tested
        assert "test_sqli" in md

    def test_to_markdown_empty(self):
        r = SecurityReport()
        md = r.to_markdown()
        assert "No security findings" in md


class TestAttackCategories:
    def test_has_common_categories(self):
        assert "injection" in ATTACK_CATEGORIES
        assert "auth_bypass" in ATTACK_CATEGORIES
        assert "path_traversal" in ATTACK_CATEGORIES
        assert "xss" in ATTACK_CATEGORIES

    def test_categories_have_descriptions(self):
        for _cat, desc in ATTACK_CATEGORIES.items():
            assert isinstance(desc, str)
            assert len(desc) > 0


class TestRunSecuritySweep:
    def test_not_git_repo(self, tmp_path: Path):
        plugin = MagicMock()
        llm = MagicMock()
        with pytest.raises(ValueError, match="Not a git repository"):
            run_security_sweep(tmp_path, plugin, llm)

    def test_known_patterns_phase(self, git_repo: Path):
        """Phase A: should run security scanners and fix known issues."""
        plugin = MagicMock()
        llm = MagicMock()

        # Security scanners find 2 issues, then after fix find 1
        plugin.run_scanners.side_effect = [
            MetricSnapshot({"bandit_high": 2}),  # baseline
            MetricSnapshot({"bandit_high": 1}),  # after fix
        ]
        plugin.run_tests.return_value = RunResult(passed=True)
        plugin.name = "python"
        llm.generate_exploit_hypothesis.return_value = None

        (git_repo / "app.py").write_text("import os\nos.system(user_input)\n")

        llm.analyze_issues.return_value = Suggestion(
            file="app.py", issue="OS command injection",
            reasoning="os.system with user input", priority=1,
        )
        llm.generate_fix.return_value = Fix(
            file="app.py",
            original="os.system(user_input)",
            replacement="subprocess.run([user_input], shell=False)",
            reasoning="use subprocess without shell",
        )

        history, report_path, sec_report = run_security_sweep(
            git_repo, plugin, llm, budget=1,
        )
        assert report_path is not None
        assert report_path.exists()

    def test_generates_report_with_security_section(self, git_repo: Path):
        """Report should contain security-specific sections."""
        plugin = MagicMock()
        llm = MagicMock()

        plugin.run_scanners.return_value = MetricSnapshot({"bandit_high": 0})
        plugin.run_tests.return_value = RunResult(passed=True)
        plugin.name = "python"

        history, report_path, sec_report = run_security_sweep(
            git_repo, plugin, llm, budget=1,
        )
        assert report_path is not None
        report_content = report_path.read_text()
        assert "security" in report_content.lower()


class TestAdversarialDiscovery:
    def test_exploit_test_written_to_security_dir(self, git_repo: Path):
        """When adversarial finds a vuln, regression test should be saved."""
        plugin = MagicMock()
        llm = MagicMock()

        plugin.run_scanners.return_value = MetricSnapshot({"bandit_high": 0})
        plugin.run_tests.return_value = RunResult(passed=True)
        plugin.name = "python"

        # Create a vulnerable file
        (git_repo / "app.py").write_text("def handle(req):\n    eval(req.input)\n")
        subprocess.run(["git", "add", "."], cwd=git_repo, capture_output=True)
        subprocess.run(["git", "commit", "-m", "add app"], cwd=git_repo, capture_output=True)

        # LLM generates exploit hypothesis
        llm.generate_exploit_hypothesis.return_value = {
            "category": "injection",
            "description": "eval() with user input allows code execution",
            "exploit_test": (
                "def test_eval_injection():\n"
                "    from app import handle\n"
                "    class FakeReq:\n"
                "        input = '__import__(\"os\").getcwd()'\n"
                "    # Should raise or be blocked\n"
                "    try:\n"
                "        result = handle(FakeReq())\n"
                "        assert False, 'eval injection succeeded'\n"
                "    except Exception:\n"
                "        pass\n"
            ),
            "file": "app.py",
        }

        # LLM generates fix
        llm.analyze_issues.return_value = Suggestion(
            file="app.py", issue="eval injection", reasoning="r", priority=1,
        )
        llm.generate_fix.return_value = Fix(
            file="app.py",
            original="eval(req.input)",
            replacement="str(req.input)",
            reasoning="remove eval",
        )

        history, report_path, sec_report = run_security_sweep(
            git_repo, plugin, llm, budget=5, adversarial_budget=1,
        )

        # Check that security dir was created
        security_tests_dir = git_repo / "tests" / "security"
        assert security_tests_dir.exists() or sec_report.hypotheses_tested > 0


class TestSecuritySafety:
    """Tests that security mode itself is safe."""

    def test_commit_prefix_is_security(self, git_repo: Path):
        """Security fixes should use 'security:' commit prefix."""
        plugin = MagicMock()
        llm = MagicMock()

        plugin.run_scanners.side_effect = [
            MetricSnapshot({"bandit_high": 1}),  # initial_baseline in run_security_sweep
            MetricSnapshot({"bandit_high": 1}),  # baseline in loop.run()
            MetricSnapshot({"bandit_high": 0}),  # after fix in _run_experiment
        ]
        plugin.run_tests.return_value = RunResult(passed=True)
        plugin.name = "python"
        llm.generate_exploit_hypothesis.return_value = None

        (git_repo / "app.py").write_text("BAD_CODE")
        subprocess.run(["git", "add", "."], cwd=git_repo, capture_output=True)
        subprocess.run(["git", "commit", "-m", "add app"], cwd=git_repo, capture_output=True)

        llm.analyze_issues.return_value = Suggestion(
            file="app.py", issue="fix vuln", reasoning="r", priority=1,
        )
        llm.generate_fix.return_value = Fix(
            file="app.py", original="BAD_CODE", replacement="SAFE_CODE", reasoning="r",
        )

        run_security_sweep(git_repo, plugin, llm, budget=1)

        result = subprocess.run(
            ["git", "log", "-1", "--format=%s"], cwd=git_repo,
            capture_output=True, text=True,
        )
        assert result.stdout.strip().startswith("security:")
