"""Security sweep mode — known patterns + adversarial discovery."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from autosweep.core.experiment_log import ExperimentLog
from autosweep.core.git import atomic_commit, create_branch, is_git_repo
from autosweep.core.loop import AutoresearchLoop, LoopConfig
from autosweep.core.metrics import MetricHistory
from autosweep.core.reporter import generate_report, save_report
from autosweep.languages.base import LanguagePlugin
from autosweep.llm.base import LLMProvider

log = logging.getLogger(__name__)

ATTACK_CATEGORIES: dict[str, str] = {
    "injection": "SQL injection, OS command injection, code injection (eval, exec)",
    "auth_bypass": "Authentication bypass, broken access control, privilege escalation",
    "path_traversal": "Path traversal, directory traversal, file inclusion (LFI/RFI)",
    "xss": "Cross-site scripting — reflected, stored, DOM-based",
    "ssrf": "Server-side request forgery — internal service access via user-controlled URLs",
    "race_condition": "Race conditions, TOCTOU bugs, concurrent state corruption",
    "deserialization": "Insecure deserialization — pickle, unserialize, yaml.load",
    "crypto": "Weak cryptography — hardcoded keys, weak algorithms, predictable randomness",
    "info_leak": "Information disclosure — stack traces, debug endpoints, verbose errors",
    "mass_assignment": "Mass assignment — unfiltered request data bound to models/objects",
    "rate_limiting": "Missing or disabled rate limiting on auth/resource endpoints",
    "security_headers": "Missing security headers — CORS, CSP, X-Frame-Options, HSTS",
    "docs_vs_reality": "Security documentation claims not matching code implementation",
}


@dataclass
class SecurityFinding:
    """A single security finding."""

    severity: str  # HIGH, MEDIUM, LOW
    category: str  # from ATTACK_CATEGORIES
    file: str
    description: str
    status: str  # fixed, manual_review, false_positive


@dataclass
class SecurityReport:
    """Aggregated security report."""

    findings: list[SecurityFinding] = field(default_factory=list)
    hypotheses_tested: int = 0
    hypotheses_confirmed: int = 0
    regression_tests_added: list[str] = field(default_factory=list)

    def to_markdown(self) -> str:
        lines = ["## Security Findings", ""]

        if not self.findings:
            lines.append("No security findings.")
            lines.append("")
        else:
            lines.extend([
                "| Severity | Category | File | Description | Status |",
                "|----------|----------|------|-------------|--------|",
            ])
            for f in self.findings:
                lines.append(
                    f"| {f.severity} | {f.category} | `{f.file}` | {f.description} | {f.status} |"
                )
            lines.append("")

        lines.extend([
            "## Adversarial Discovery",
            "",
            f"- Hypotheses tested: {self.hypotheses_tested}",
            f"- Hypotheses confirmed: {self.hypotheses_confirmed}",
            "",
        ])

        if self.regression_tests_added:
            lines.extend(["### Regression Tests Added", ""])
            for t in self.regression_tests_added:
                lines.append(f"- `{t}`")
            lines.append("")

        return "\n".join(lines)


def run_security_sweep(
    repo: Path,
    plugin: LanguagePlugin,
    llm: LLMProvider,
    budget: int = 30,
    adversarial_budget: int = 5,
    verbose: bool = False,
) -> tuple[MetricHistory, Path | None, SecurityReport]:
    """Run a security sweep: known patterns (Phase A) + adversarial (Phase B).

    Returns (history, report_path, security_report).
    """
    if not is_git_repo(repo):
        raise ValueError(f"Not a git repository: {repo}")

    sec_report = SecurityReport()

    # Install tools
    log.info("Installing tools for %s...", plugin.name)
    plugin.install_tools(repo)

    # Create branch
    branch_name = create_branch(repo, "security")

    # --- Phase A: Known Patterns ---
    log.info("Phase A: Known patterns scan...")
    initial_baseline = plugin.run_scanners(repo)

    # Run autoresearch loop with security commit prefix
    date_str = datetime.now().strftime("%Y-%m-%d")
    log_path = repo / f"autosweep-log-{date_str}.jsonl"
    config = LoopConfig(repo=repo, budget=budget, verbose=verbose, commit_prefix="security")
    with ExperimentLog(log_path) as exp_log:
        config.experiment_log = exp_log
        exp_log.write_session_header(str(repo), budget, "security")
        loop = AutoresearchLoop(config, plugin, llm)
        history = loop.run()
        exp_log.write_session_end({
            "accepted": history.accepted_count,
            "rejected": history.rejected_count,
            "total": history.total_count,
        })

    # Collect findings from accepted experiments
    for record in history.records:
        if record.accepted:
            sec_report.findings.append(SecurityFinding(
                severity="MEDIUM",
                category="known_pattern",
                file=record.file_changed,
                description=record.description,
                status="fixed",
            ))

    # --- Phase B: Adversarial Discovery ---
    if adversarial_budget > 0:
        log.info("Phase B: Adversarial discovery...")
        _run_adversarial_phase(
            repo, plugin, llm, adversarial_budget, sec_report, history,
        )

    # Cleanup exploit environment
    if hasattr(plugin, "cleanup"):
        plugin.cleanup()

    # Generate combined report
    report = generate_report("security", repo, initial_baseline, history, branch_name)
    report += "\n\n" + sec_report.to_markdown()
    report_path = save_report(report, repo)
    log.info("Report saved: %s", report_path)

    return history, report_path, sec_report



def _run_adversarial_phase(
    repo: Path,
    plugin: LanguagePlugin,
    llm: LLMProvider,
    budget: int,
    sec_report: SecurityReport,
    history: MetricHistory,
) -> None:
    """Phase B: LLM as pentester — generate and test exploit hypotheses."""
    from autosweep.exploit.environment import FRAMEWORK_DETECTORS, get_source_extensions

    framework = ""
    for fw_name, detector in FRAMEWORK_DETECTORS.items():
        if detector(repo):
            framework = fw_name
            break

    source_files: dict[str, str] = {}
    for ext in get_source_extensions(framework):
        for path in repo.rglob(ext):
            rel = path.relative_to(repo)
            parts = rel.parts
            if any(p.startswith(".") or p in ("node_modules", ".venv", "venv", "__pycache__")
                   for p in parts):
                continue
            try:
                source_files[str(rel)] = path.read_text()
            except (UnicodeDecodeError, PermissionError):
                continue

    if not source_files:
        return

    past_hypotheses: list[str] = []
    security_tests_dir = repo / "tests" / "security"
    categories = list(ATTACK_CATEGORIES.items())

    for i in range(min(budget, len(categories))):
        category, description = categories[i % len(categories)]
        log.info("Adversarial hypothesis %d/%d: %s", i + 1, budget, category)

        hypothesis = llm.generate_exploit_hypothesis(
            source_files, category, description, past_hypotheses,
        )

        if hypothesis is None:
            continue

        sec_report.hypotheses_tested += 1
        past_hypotheses.append(hypothesis.get("description", ""))

        exploit_test = hypothesis.get("exploit_test", "")
        target_file = hypothesis.get("file", "")

        if not exploit_test or not target_file:
            continue

        # Write exploit test to temp file and run it
        security_tests_dir.mkdir(parents=True, exist_ok=True)
        test_filename = f"test_{category}_{i}.py"
        test_path = security_tests_dir / test_filename

        # Sanitize: don't allow destructive operations in exploit tests
        if _is_exploit_test_safe(exploit_test):
            test_path.write_text(exploit_test)

            # Run the exploit test
            test_result = plugin.run_tests(repo)

            if not test_result.passed:
                # Exploit test failed = vulnerability NOT confirmed (test couldn't prove it)
                test_path.unlink(missing_ok=True)
            else:
                # Exploit test passed = vulnerability confirmed
                sec_report.hypotheses_confirmed += 1
                sec_report.regression_tests_added.append(str(test_path.relative_to(repo)))

                sec_report.findings.append(SecurityFinding(
                    severity="HIGH",
                    category=category,
                    file=target_file,
                    description=hypothesis.get("description", "Adversarial finding"),
                    status="manual_review",
                ))

                # Commit the regression test
                try:
                    atomic_commit(
                        repo,
                        [str(test_path.relative_to(repo))],
                        f"test: security regression test for {category}",
                    )
                except Exception as e:
                    log.warning("Failed to commit regression test: %s", e)
        else:
            log.warning("Exploit test rejected as unsafe for %s", category)


def _is_exploit_test_safe(test_code: str) -> bool:
    """Check if an exploit test is safe to run (no destructive operations)."""
    dangerous_patterns = [
        "os.remove", "os.unlink", "shutil.rmtree",
        "os.system(", "subprocess.call(",
        "open(", "write(",  # only block raw file writes outside of test assertions
        "__import__('os')", "__import__(\"os\")",
        "rm -rf", "DROP TABLE", "DELETE FROM",
        "requests.post", "httpx.post",  # no outbound network calls
    ]
    # Allow common test patterns
    safe_overrides = ["assert", "pytest.raises", "with pytest"]

    for pattern in dangerous_patterns:
        if pattern in test_code:
            # Check if it's inside an assertion context
            lines_with_pattern = [
                line.strip() for line in test_code.splitlines()
                if pattern in line
            ]
            for line in lines_with_pattern:
                if not any(safe in line for safe in safe_overrides):
                    return False
    return True
