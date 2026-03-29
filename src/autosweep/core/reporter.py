"""Markdown report generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from autosweep.core.metrics import MetricHistory, MetricSnapshot


def generate_report(
    mode: str,
    repo: Path,
    initial_baseline: MetricSnapshot,
    history: MetricHistory,
    branch_name: str,
) -> str:
    """Generate a markdown report of the autosweep session."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    final = history.current_baseline or initial_baseline

    lines = [
        f"# Autosweep Report — {mode}",
        "",
        f"**Date**: {now}",
        f"**Repository**: `{repo}`",
        f"**Branch**: `{branch_name}`",
        f"**Experiments**: {history.total_count} total, "
        f"{history.accepted_count} accepted, {history.rejected_count} rejected",
        "",
        "## Summary",
        "",
        "| Metric | Before | After | Change |",
        "|--------|--------|-------|--------|",
    ]

    all_keys = sorted(set(initial_baseline.values.keys()) | set(final.values.keys()))
    for key in all_keys:
        before = initial_baseline.values.get(key, 0)
        after = final.values.get(key, 0)
        diff = after - before
        sign = "+" if diff > 0 else ""
        emoji = "✅" if diff < 0 else ("⚠️" if diff > 0 else "—")
        lines.append(f"| {key} | {before} | {after} | {sign}{diff} {emoji} |")

    lines.extend([
        "",
        f"**Total before**: {initial_baseline.total()}",
        f"**Total after**: {final.total()}",
        f"**Reduction**: {initial_baseline.total() - final.total()}",
        "",
    ])

    if history.records:
        lines.extend([
            "## Experiments",
            "",
            "| # | File | Description | Result |",
            "|---|------|-------------|--------|",
        ])
        for r in history.records:
            status = "✅ accepted" if r.accepted else f"❌ {r.reason}"
            lines.append(f"| {r.experiment_id} | `{r.file_changed}` | {r.description} | {status} |")
        lines.append("")

    # Timing section — only if any record has timing data
    if any(r.duration_s > 0 for r in history.records):
        lines.extend([
            "## Timing",
            "",
            "| # | Duration | Analyze | Fix | Test | Scan | Search |",
            "|---|----------|---------|-----|------|------|--------|",
        ])
        for r in history.records:
            if r.duration_s > 0:
                analyze = f"{r.step_timings.get('analyze', 0):.1f}s"
                fix = f"{r.step_timings.get('fix', 0):.1f}s"
                test = f"{r.step_timings.get('test', 0):.1f}s"
                scan = f"{r.step_timings.get('scan', 0):.1f}s"
                search = "🔍" if r.search_used else ""
                lines.append(
                    f"| {r.experiment_id} | {r.duration_s:.1f}s "
                    f"| {analyze} | {fix} | {test} | {scan} | {search} |"
                )
        lines.extend([
            "",
            f"**Total time**: {history.total_duration:.1f}s",
            f"**Average per experiment**: {history.average_duration:.1f}s",
            "",
        ])

    return "\n".join(lines)


def save_report(report: str, repo: Path) -> Path:
    """Save report to file and return the path."""
    date_str = datetime.now().strftime("%Y-%m-%d")
    report_path = repo / f"autosweep-report-{date_str}.md"
    report_path.write_text(report)
    return report_path


def append_verification_section(report: str, verification_md: str) -> str:
    """Append a V2 verification section to an existing report."""
    return report + "\n\n" + verification_md
