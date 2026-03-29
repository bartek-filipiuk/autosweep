"""V2-driven security sweep mode."""

from __future__ import annotations

import logging
from pathlib import Path

import click

from autosweep.checkers.base import CheckerFinding
from autosweep.checkers.registry import get_checker_by_name
from autosweep.core.git import create_branch, is_git_repo
from autosweep.core.loop import AutoresearchLoop, LoopConfig
from autosweep.core.metrics import MetricHistory
from autosweep.core.reporter import save_report
from autosweep.languages.base import LanguagePlugin
from autosweep.llm.base import LLMProvider
from autosweep.modes.security import (
    ATTACK_CATEGORIES,
    SecurityFinding,
    SecurityReport,
    _is_exploit_test_safe,
)
from autosweep.v2.actions import V2ActionPlan
from autosweep.v2.mapper import V2_TO_AUTOSWEEP
from autosweep.v2.parser import V2ReportData, parse_v2_report
from autosweep.v2.recommender import ModuleRecommender

log = logging.getLogger(__name__)


def run_v2_driven_sweep(
    repo: Path,
    plugin: LanguagePlugin,
    llm: LLMProvider,
    v2_report_path: Path,
    auto_fix: bool = False,
    budget: int = 30,
    verbose: bool = False,
) -> tuple[MetricHistory | None, Path | None, SecurityReport, list[CheckerFinding]]:
    """Run a V2-driven security sweep.

    Parses a V2 audit report, recommends actions, and executes them
    with user confirmation.

    Returns (history, report_path, security_report, checker_findings).
    """
    if not is_git_repo(repo):
        raise ValueError(f"Not a git repository: {repo}")

    # Step 1: Parse V2 report
    click.echo("\n--- Parsing V2 audit report ---")
    v2_data = parse_v2_report(v2_report_path, llm)

    if not v2_data.findings:
        click.echo("No findings in V2 report. Nothing to do.")
        return None, None, SecurityReport(), []

    # Step 2: Display findings
    _print_findings_summary(v2_data)

    # Step 3: Generate recommendations
    recommender = ModuleRecommender()
    plan = recommender.recommend(v2_data.findings)
    _print_action_plan(plan)

    # Step 4: User confirmation
    if not click.confirm("\nProceed with this action plan?", default=True):
        click.echo("Aborted by user.")
        return None, None, SecurityReport(), []

    # Step 5: Execute
    click.echo("\n--- Executing action plan ---")
    sec_report = SecurityReport()
    all_checker_findings: list[CheckerFinding] = []
    history: MetricHistory | None = None

    # 5a: Run checkers
    checker_findings = _run_checkers(repo, plan, v2_data)
    all_checker_findings.extend(checker_findings)
    for cf in checker_findings:
        sec_report.findings.append(
            SecurityFinding(
                severity=cf.severity,
                category=cf.category,
                file=cf.file,
                description=cf.description,
                status="checker_confirmed",
            )
        )

    # 5b: Generate exploit tests (adversarial)
    if plan.test_actions:
        click.echo(f"\nGenerating exploit tests for {len(plan.test_actions)} findings...")
        _run_v2_adversarial(repo, plugin, llm, v2_data, plan, sec_report)

    # 5c: Auto-fix (if enabled)
    if auto_fix and plan.fix_actions:
        click.echo(f"\nAuto-fixing {len(plan.fix_actions)} findings (budget: {budget})...")
        plugin.install_tools(repo)
        create_branch(repo, "v2-fix")
        config = LoopConfig(repo=repo, budget=budget, verbose=verbose, commit_prefix="v2-fix")
        loop = AutoresearchLoop(config, plugin, llm)
        history = loop.run()
    elif auto_fix:
        click.echo("\nNo auto-fixable findings in action plan.")

    # Step 6: Report
    report_lines = [
        "# Autosweep V2-Driven Security Report",
        "",
        f"**V2 Report**: `{v2_report_path}`",
        f"**Findings parsed**: {len(v2_data.findings)}",
        f"**Actions executed**: {len(plan.actions)}",
        "",
    ]

    if all_checker_findings:
        report_lines.extend(
            [
                "## Checker Findings",
                "",
                "| Checker | Severity | Category | File | Description |",
                "|---------|----------|----------|------|-------------|",
            ]
        )
        for cf in all_checker_findings:
            report_lines.append(
                f"| {cf.checker} | {cf.severity} | {cf.category} | `{cf.file}` | {cf.description} |"
            )
        report_lines.append("")

    report_lines.append(sec_report.to_markdown())

    if plan.new_modules_needed:
        report_lines.extend(
            [
                "## Coverage Gaps",
                "",
                "V2 found issues in categories without Autosweep checkers:",
                "",
            ]
        )
        for gap in plan.new_modules_needed:
            report_lines.append(f"- **{gap}**: needs new checker module")
        report_lines.append("")

    report = "\n".join(report_lines)
    report_path = save_report(report, repo)
    click.echo(f"\nReport saved: {report_path}")

    return history, report_path, sec_report, all_checker_findings


def _print_findings_summary(v2_data: V2ReportData) -> None:
    """Print a summary of V2 findings."""
    click.echo(f"\nV2 Audit: {v2_data.stack or 'unknown stack'}")
    click.echo(f"Test quality: {v2_data.test_quality or 'not assessed'}")
    click.echo(f"Deep Dive score: {v2_data.score}")
    click.echo(f"\nFindings ({len(v2_data.findings)}):")

    severity_colors = {"CRITICAL": "red", "HIGH": "yellow", "MEDIUM": "cyan", "LOW": "white"}
    for f in v2_data.findings:
        color = severity_colors.get(f.severity, "white")
        click.echo(click.style(f"  [{f.severity}]", fg=color) + f" {f.id}: {f.title}")
        click.echo(f"         {f.file}" + (f":{f.line}" if f.line else ""))


def _print_action_plan(plan: V2ActionPlan) -> None:
    """Print the recommended action plan."""
    click.echo(
        f"\n--- Action Plan ({len(plan.actions)} actions, est. budget: {plan.estimated_budget}) ---"
    )

    type_labels = {
        "run_checker": "CHECKER",
        "generate_test": "TEST",
        "autoresearch_target": "FIX",
        "manual_review": "MANUAL",
    }
    for action in plan.actions:
        label = type_labels.get(action.action_type, "?")
        click.echo(f"  [{label}] {action.description}")

    if plan.new_modules_needed:
        click.echo(f"\n  Gaps (no checker): {', '.join(plan.new_modules_needed)}")


def _run_checkers(
    repo: Path,
    plan: V2ActionPlan,
    v2_data: V2ReportData,
) -> list[CheckerFinding]:
    """Run all checkers referenced in the action plan."""
    findings: list[CheckerFinding] = []
    checker_names = {a.module for a in plan.checker_actions}

    # Collect source files for checkers
    source_files: dict[str, str] = {}
    for path in repo.rglob("*.py"):
        rel = path.relative_to(repo)
        parts = rel.parts
        if any(
            p.startswith(".") or p in ("node_modules", ".venv", "venv", "__pycache__")
            for p in parts
        ):
            continue
        try:
            source_files[str(rel)] = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, PermissionError):
            continue

    for name in sorted(checker_names):
        checker = get_checker_by_name(name)
        if checker is None:
            log.warning("Checker not found: %s", name)
            continue
        click.echo(f"  Running checker: {checker.name}...")
        result = checker.check(repo, source_files)
        findings.extend(result)
        click.echo(f"    Found {len(result)} issues")

    return findings


def _run_v2_adversarial(
    repo: Path,
    plugin: LanguagePlugin,
    llm: LLMProvider,
    v2_data: V2ReportData,
    plan: V2ActionPlan,
    sec_report: SecurityReport,
) -> None:
    """Run adversarial testing targeted at V2 findings with exploit steps."""
    from autosweep.exploit.environment import FRAMEWORK_DETECTORS, get_source_extensions

    # Get source files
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
            if any(
                p.startswith(".") or p in ("node_modules", ".venv", "venv", "__pycache__")
                for p in parts
            ):
                continue
            try:
                source_files[str(rel)] = path.read_text()
            except (UnicodeDecodeError, PermissionError):
                continue

    if not source_files:
        return

    # For each finding with exploit steps, generate targeted hypothesis
    test_findings = [
        f for f in v2_data.findings if f.id in {a.finding_id for a in plan.test_actions}
    ]

    for finding in test_findings:
        # Build context from V2 finding
        context = (
            f"V2 audit found: {finding.title}\n"
            f"Category: {finding.category}\n"
            f"File: {finding.file}\n"
            f"Evidence: {finding.evidence}\n"
            f"Exploit steps from audit:\n"
        )
        for i, step in enumerate(finding.exploit_steps, 1):
            context += f"  {i}. {step}\n"

        # Map to attack category
        autosweep_cats = V2_TO_AUTOSWEEP.get(finding.category, [])
        category = autosweep_cats[0] if autosweep_cats else "injection"
        description = ATTACK_CATEGORIES.get(category, finding.title)

        hypothesis = llm.generate_exploit_hypothesis(
            source_files,
            category,
            f"{description}\n\nV2 context:\n{context}",
            [],
        )

        if hypothesis is None:
            continue

        sec_report.hypotheses_tested += 1

        exploit_test = hypothesis.get("exploit_test", "")
        if not exploit_test or not _is_exploit_test_safe(exploit_test):
            continue

        # Write and run exploit test
        security_tests_dir = repo / "tests" / "security"
        security_tests_dir.mkdir(parents=True, exist_ok=True)
        test_path = security_tests_dir / f"test_v2_{finding.id.lower()}.py"
        test_path.write_text(exploit_test)

        test_result = plugin.run_tests(repo)
        if test_result.passed:
            sec_report.hypotheses_confirmed += 1
            sec_report.regression_tests_added.append(str(test_path.relative_to(repo)))
            sec_report.findings.append(
                SecurityFinding(
                    severity=finding.severity,
                    category=category,
                    file=finding.file,
                    description=f"V2 finding confirmed: {finding.title}",
                    status="confirmed",
                )
            )
        else:
            test_path.unlink(missing_ok=True)
