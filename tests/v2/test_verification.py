"""Tests for V2 finding verification."""

from __future__ import annotations

from autosweep.checkers.base import CheckerFinding
from autosweep.core.metrics import ExperimentRecord, MetricHistory, MetricSnapshot
from autosweep.modes.security import SecurityFinding, SecurityReport
from autosweep.v2.parser import V2Finding, V2ReportData
from autosweep.v2.verification import (
    FindingStatus,
    V2VerificationReport,
    _determine_status,
    verify_findings,
)


# --- Helpers ---


def _make_finding(
    *,
    id: str = "F1",
    title: str = "Test finding",
    severity: str = "HIGH",
    category: str = "injection",
    file: str = "src/app.py",
    chained_with: list[str] | None = None,
) -> V2Finding:
    return V2Finding(
        id=id,
        title=title,
        severity=severity,
        category=category,
        file=file,
        chained_with=chained_with or [],
    )


def _make_v2_data(findings: list[V2Finding] | None = None) -> V2ReportData:
    return V2ReportData(findings=findings or [])


def _make_history(accepted_files: list[str] | None = None) -> MetricHistory:
    history = MetricHistory()
    for i, f in enumerate(accepted_files or []):
        record = ExperimentRecord(
            experiment_id=i + 1,
            description=f"Fix {f}",
            file_changed=f,
            baseline=MetricSnapshot(values={"errors": 5}),
            result=MetricSnapshot(values={"errors": 4}),
            accepted=True,
            reason="improved",
        )
        history.add_record(record)
    return history


def _make_sec_report(
    *,
    regression_tests: list[str] | None = None,
    confirmed_findings: list[SecurityFinding] | None = None,
) -> SecurityReport:
    report = SecurityReport(
        regression_tests_added=regression_tests or [],
    )
    if confirmed_findings:
        report.findings = confirmed_findings
    return report


# --- FindingStatus ---


class TestFindingStatus:
    def test_creation(self) -> None:
        fs = FindingStatus(
            finding_id="F1",
            title="SQL Injection",
            original_severity="HIGH",
            status="FIXED",
            evidence="File modified",
            actions_taken=["Auto-fixed in src/app.py"],
        )
        assert fs.finding_id == "F1"
        assert fs.title == "SQL Injection"
        assert fs.original_severity == "HIGH"
        assert fs.status == "FIXED"
        assert fs.evidence == "File modified"
        assert fs.actions_taken == ["Auto-fixed in src/app.py"]

    def test_defaults(self) -> None:
        fs = FindingStatus(
            finding_id="F2",
            title="XSS",
            original_severity="MEDIUM",
            status="UNRESOLVED",
        )
        assert fs.evidence == ""
        assert fs.actions_taken == []


# --- V2VerificationReport.summary ---


class TestV2VerificationReportSummary:
    def test_summary_counts(self) -> None:
        report = V2VerificationReport(statuses=[
            FindingStatus("F1", "A", "HIGH", "FIXED"),
            FindingStatus("F2", "B", "MEDIUM", "FIXED"),
            FindingStatus("F3", "C", "LOW", "UNRESOLVED"),
            FindingStatus("F4", "D", "HIGH", "TEST_ADDED"),
        ])
        assert report.summary == {"FIXED": 2, "UNRESOLVED": 1, "TEST_ADDED": 1}

    def test_summary_empty(self) -> None:
        report = V2VerificationReport()
        assert report.summary == {}


# --- V2VerificationReport.to_markdown ---


class TestV2VerificationReportToMarkdown:
    def test_markdown_with_statuses(self) -> None:
        report = V2VerificationReport(statuses=[
            FindingStatus(
                "F1", "SQL Injection", "HIGH", "FIXED",
                evidence="File modified by autoresearch loop",
                actions_taken=["Auto-fixed in src/app.py"],
            ),
            FindingStatus(
                "F2", "XSS", "MEDIUM", "UNRESOLVED",
                evidence="No action taken",
            ),
        ])
        md = report.to_markdown()
        assert "## V2 Finding Verification" in md
        assert "**Total findings**: 2" in md
        assert "FIXED: 1" in md
        assert "UNRESOLVED: 1" in md
        assert "| Finding | Severity | Status | Evidence | Actions |" in md
        assert "F1: SQL Injection" in md
        assert "**FIXED**" in md
        assert "F2: XSS" in md
        assert "**UNRESOLVED**" in md

    def test_markdown_empty(self) -> None:
        report = V2VerificationReport()
        md = report.to_markdown()
        assert "## V2 Finding Verification" in md
        assert "**Total findings**: 0" in md
        assert "No findings to verify." in md
        # Should NOT contain the table header
        assert "| Finding |" not in md

    def test_markdown_long_evidence_truncated(self) -> None:
        long_evidence = "A" * 100
        report = V2VerificationReport(statuses=[
            FindingStatus("F1", "Test", "HIGH", "FIXED", evidence=long_evidence),
        ])
        md = report.to_markdown()
        assert "..." in md
        # The truncated evidence should be 60 chars + "..."
        assert "A" * 60 + "..." in md

    def test_markdown_actions_joined(self) -> None:
        report = V2VerificationReport(statuses=[
            FindingStatus(
                "F1", "Test", "HIGH", "FIXED",
                actions_taken=["Auto-fixed in src/app.py", "Regression test added"],
            ),
        ])
        md = report.to_markdown()
        assert "Auto-fixed in src/app.py; Regression test added" in md

    def test_markdown_no_actions_shows_dash(self) -> None:
        report = V2VerificationReport(statuses=[
            FindingStatus("F1", "Test", "HIGH", "UNRESOLVED"),
        ])
        md = report.to_markdown()
        assert "| - |" in md


# --- verify_findings ---


class TestVerifyFindings:
    def test_finding_file_fixed(self) -> None:
        finding = _make_finding(file="src/app.py")
        v2_data = _make_v2_data([finding])
        history = _make_history(["src/app.py"])
        sec_report = _make_sec_report()
        result = verify_findings(v2_data, history, sec_report, [])
        assert len(result.statuses) == 1
        assert result.statuses[0].status == "FIXED"

    def test_finding_test_added(self) -> None:
        finding = _make_finding(id="F1", category="injection", file="src/app.py")
        v2_data = _make_v2_data([finding])
        history = _make_history()
        sec_report = _make_sec_report(regression_tests=["tests/security/test_injection_0.py"])
        result = verify_findings(v2_data, history, sec_report, [])
        assert len(result.statuses) == 1
        assert result.statuses[0].status == "TEST_ADDED"

    def test_finding_partially_fixed(self) -> None:
        finding = _make_finding(file="src/app.py")
        v2_data = _make_v2_data([finding])
        history = _make_history()
        sec_report = _make_sec_report()
        checker_findings = [
            CheckerFinding(
                checker="headers",
                severity="MEDIUM",
                category="config",
                file="src/app.py",
                line=10,
                description="Missing header",
                evidence="...",
                recommendation="Add header",
            ),
        ]
        result = verify_findings(v2_data, history, sec_report, checker_findings)
        assert len(result.statuses) == 1
        assert result.statuses[0].status == "PARTIALLY_FIXED"

    def test_finding_unresolved(self) -> None:
        finding = _make_finding(file="src/app.py")
        v2_data = _make_v2_data([finding])
        history = _make_history()
        sec_report = _make_sec_report()
        result = verify_findings(v2_data, history, sec_report, [])
        assert len(result.statuses) == 1
        assert result.statuses[0].status == "UNRESOLVED"

    def test_critical_chained_needs_manual_review(self) -> None:
        finding = _make_finding(
            severity="CRITICAL",
            chained_with=["F2"],
            file="src/auth.py",
        )
        v2_data = _make_v2_data([finding])
        history = _make_history(["src/auth.py"])
        sec_report = _make_sec_report()
        result = verify_findings(v2_data, history, sec_report, [])
        assert len(result.statuses) == 1
        assert result.statuses[0].status == "NEEDS_MANUAL_REVIEW"

    def test_finding_fix_and_test(self) -> None:
        finding = _make_finding(id="F1", category="injection", file="src/app.py")
        v2_data = _make_v2_data([finding])
        history = _make_history(["src/app.py"])
        sec_report = _make_sec_report(regression_tests=["tests/security/test_injection_0.py"])
        result = verify_findings(v2_data, history, sec_report, [])
        assert len(result.statuses) == 1
        assert result.statuses[0].status == "FIXED"

    def test_empty_v2_data(self) -> None:
        v2_data = _make_v2_data([])
        history = _make_history()
        sec_report = _make_sec_report()
        result = verify_findings(v2_data, history, sec_report, [])
        assert len(result.statuses) == 0
        assert result.summary == {}

    def test_history_none(self) -> None:
        finding = _make_finding(file="src/app.py")
        v2_data = _make_v2_data([finding])
        sec_report = _make_sec_report()
        result = verify_findings(v2_data, None, sec_report, [])
        assert len(result.statuses) == 1
        assert result.statuses[0].status == "UNRESOLVED"

    def test_multiple_findings_mixed_statuses(self) -> None:
        findings = [
            _make_finding(id="F1", file="src/app.py"),
            _make_finding(id="F2", file="src/auth.py", category="auth"),
            _make_finding(id="F3", file="src/utils.py"),
        ]
        v2_data = _make_v2_data(findings)
        history = _make_history(["src/app.py"])
        sec_report = _make_sec_report(regression_tests=["tests/security/test_auth_1.py"])
        result = verify_findings(v2_data, history, sec_report, [])
        statuses = {s.finding_id: s.status for s in result.statuses}
        assert statuses["F1"] == "FIXED"
        assert statuses["F2"] == "TEST_ADDED"
        assert statuses["F3"] == "UNRESOLVED"

    def test_adversarial_confirmed_adds_evidence(self) -> None:
        finding = _make_finding(id="F1", title="SQL Injection in login", file="src/app.py")
        v2_data = _make_v2_data([finding])
        history = _make_history()
        sec_report = _make_sec_report(
            confirmed_findings=[
                SecurityFinding(
                    severity="HIGH",
                    category="injection",
                    file="src/app.py",
                    description="SQL Injection in login endpoint",
                    status="confirmed",
                ),
            ],
        )
        result = verify_findings(v2_data, history, sec_report, [])
        assert "Confirmed by adversarial testing" in result.statuses[0].evidence


# --- _determine_status ---


class TestDetermineStatus:
    def test_file_fixed(self) -> None:
        finding = _make_finding(file="src/app.py")
        status, evidence, actions = _determine_status(
            finding, fixed_files={"src/app.py"}, test_files=set(),
            confirmed_descriptions=set(), checker_files=set(),
        )
        assert status == "FIXED"
        assert "File modified by autoresearch loop" in evidence
        assert any("Auto-fixed" in a for a in actions)

    def test_test_added(self) -> None:
        finding = _make_finding(id="F1", category="injection", file="src/app.py")
        status, evidence, actions = _determine_status(
            finding, fixed_files=set(),
            test_files={"tests/security/test_injection_0.py"},
            confirmed_descriptions=set(), checker_files=set(),
        )
        assert status == "TEST_ADDED"
        assert "Exploit test generated and confirmed" in evidence

    def test_checker_hit_only(self) -> None:
        finding = _make_finding(file="src/app.py")
        status, evidence, actions = _determine_status(
            finding, fixed_files=set(), test_files=set(),
            confirmed_descriptions=set(), checker_files={"src/app.py"},
        )
        assert status == "PARTIALLY_FIXED"
        assert "Checker found related issue" in evidence

    def test_nothing(self) -> None:
        finding = _make_finding(file="src/app.py")
        status, evidence, actions = _determine_status(
            finding, fixed_files=set(), test_files=set(),
            confirmed_descriptions=set(), checker_files=set(),
        )
        assert status == "UNRESOLVED"
        assert evidence == "No action taken"
        assert actions == []

    def test_critical_chained(self) -> None:
        finding = _make_finding(
            severity="CRITICAL", chained_with=["F2"], file="src/app.py",
        )
        status, evidence, actions = _determine_status(
            finding, fixed_files={"src/app.py"}, test_files=set(),
            confirmed_descriptions=set(), checker_files=set(),
        )
        assert status == "NEEDS_MANUAL_REVIEW"
        assert "CRITICAL + chained" in evidence

    def test_test_match_by_finding_id(self) -> None:
        finding = _make_finding(id="F5", category="crypto", file="src/crypto.py")
        status, _, _ = _determine_status(
            finding, fixed_files=set(),
            test_files={"tests/security/test_f5_crypto.py"},
            confirmed_descriptions=set(), checker_files=set(),
        )
        assert status == "TEST_ADDED"

    def test_adversarial_confirmed(self) -> None:
        finding = _make_finding(id="F1", title="Auth bypass", file="src/auth.py")
        status, evidence, _ = _determine_status(
            finding, fixed_files=set(), test_files=set(),
            confirmed_descriptions={"Auth bypass in /login"},
            checker_files=set(),
        )
        assert "Confirmed by adversarial testing" in evidence
        # Still UNRESOLVED since no fix or test
        assert status == "UNRESOLVED"
