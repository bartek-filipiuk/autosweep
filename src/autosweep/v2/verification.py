"""V2 finding verification — track which findings were addressed."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from autosweep.checkers.base import CheckerFinding
from autosweep.core.metrics import MetricHistory
from autosweep.modes.security import SecurityReport
from autosweep.v2.parser import V2Finding, V2ReportData

log = logging.getLogger(__name__)


@dataclass
class FindingStatus:
    """Status of a single V2 finding after Autosweep processing."""

    finding_id: str
    title: str
    original_severity: str
    status: str  # FIXED, PARTIALLY_FIXED, TEST_ADDED, UNRESOLVED, NEEDS_MANUAL_REVIEW
    evidence: str = ""
    actions_taken: list[str] = field(default_factory=list)


@dataclass
class V2VerificationReport:
    """Complete verification report after Autosweep processing."""

    statuses: list[FindingStatus] = field(default_factory=list)

    @property
    def summary(self) -> dict[str, int]:
        """Count of findings per status."""
        counts: dict[str, int] = {}
        for s in self.statuses:
            counts[s.status] = counts.get(s.status, 0) + 1
        return counts

    def to_markdown(self) -> str:
        """Render verification report as markdown."""
        lines = [
            "## V2 Finding Verification",
            "",
        ]

        # Summary
        s = self.summary
        total = len(self.statuses)
        lines.append(f"**Total findings**: {total}")
        for status, count in sorted(s.items()):
            lines.append(f"- {status}: {count}")
        lines.append("")

        if not self.statuses:
            lines.append("No findings to verify.")
            return "\n".join(lines)

        # Detail table
        lines.extend(
            [
                "| Finding | Severity | Status | Evidence | Actions |",
                "|---------|----------|--------|----------|---------|",
            ]
        )
        for fs in self.statuses:
            actions_str = "; ".join(fs.actions_taken) if fs.actions_taken else "-"
            evidence_short = fs.evidence[:60] + "..." if len(fs.evidence) > 60 else fs.evidence
            lines.append(
                f"| {fs.finding_id}: {fs.title} | {fs.original_severity} "
                f"| **{fs.status}** | {evidence_short} | {actions_str} |"
            )
        lines.append("")

        return "\n".join(lines)


def verify_findings(
    v2_data: V2ReportData,
    history: MetricHistory | None,
    sec_report: SecurityReport,
    checker_findings: list[CheckerFinding],
) -> V2VerificationReport:
    """Verify which V2 findings were addressed by Autosweep.

    Determines status for each V2 finding:
    - FIXED: Autosweep committed a fix touching the finding's file
    - TEST_ADDED: A regression test was added for this finding
    - PARTIALLY_FIXED: Checker confirmed issue but no full fix
    - UNRESOLVED: Finding not addressed
    - NEEDS_MANUAL_REVIEW: CRITICAL severity or chained findings

    Args:
        v2_data: Original V2 report data.
        history: MetricHistory from autoresearch loop (None if no auto-fix).
        sec_report: SecurityReport from adversarial testing.
        checker_findings: Findings from checker modules.
    """
    report = V2VerificationReport()

    # Build lookup maps
    fixed_files = set()
    if history:
        for record in history.records:
            if record.accepted:
                fixed_files.add(record.file_changed)

    test_files = set(sec_report.regression_tests_added)

    # Confirmed findings from adversarial
    confirmed_descriptions = {f.description for f in sec_report.findings if f.status == "confirmed"}

    # Checker-found files
    checker_files = {cf.file for cf in checker_findings}

    for finding in v2_data.findings:
        status, evidence, actions = _determine_status(
            finding,
            fixed_files,
            test_files,
            confirmed_descriptions,
            checker_files,
        )
        report.statuses.append(
            FindingStatus(
                finding_id=finding.id,
                title=finding.title,
                original_severity=finding.severity,
                status=status,
                evidence=evidence,
                actions_taken=actions,
            )
        )

    return report


def _determine_status(
    finding: V2Finding,
    fixed_files: set[str],
    test_files: set[str],
    confirmed_descriptions: set[str],
    checker_files: set[str],
) -> tuple[str, str, list[str]]:
    """Determine the verification status for a single finding."""
    actions: list[str] = []
    evidence_parts: list[str] = []

    # Check if file was fixed by autoresearch loop
    file_fixed = finding.file in fixed_files
    if file_fixed:
        actions.append(f"Auto-fixed in {finding.file}")
        evidence_parts.append("File modified by autoresearch loop")

    # Check if a test was added
    has_test = any(
        finding.id.lower() in t.lower() or finding.category in t.lower() for t in test_files
    )
    if has_test:
        actions.append("Regression test added")
        evidence_parts.append("Exploit test generated and confirmed")

    # Check if confirmed by adversarial testing
    adversarial_confirmed = any(
        finding.title in desc or finding.id in desc for desc in confirmed_descriptions
    )
    if adversarial_confirmed:
        evidence_parts.append("Confirmed by adversarial testing")

    # Check if checker found related issue
    checker_hit = finding.file in checker_files
    if checker_hit:
        actions.append("Checker confirmed issue")
        evidence_parts.append("Checker found related issue in same file")

    # Determine final status
    if finding.severity == "CRITICAL" and finding.chained_with:
        status = "NEEDS_MANUAL_REVIEW"
        evidence_parts.append("CRITICAL + chained with other findings")
    elif file_fixed and has_test or file_fixed:
        status = "FIXED"
    elif has_test:
        status = "TEST_ADDED"
    elif checker_hit and not file_fixed:
        status = "PARTIALLY_FIXED"
    else:
        status = "UNRESOLVED"

    evidence = "; ".join(evidence_parts) if evidence_parts else "No action taken"
    return status, evidence, actions
