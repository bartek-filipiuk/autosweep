"""Tests for v2/parser.py — V2 report parsing and normalization."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from autosweep.v2.parser import (
    V2Finding,
    V2ReportData,
    _normalize_category,
    _raw_to_report_data,
    parse_v2_report,
)


def _make_llm(raw_output: dict) -> MagicMock:
    """Create a mock LLMProvider that returns raw_output from parse_security_report."""
    llm = MagicMock()
    llm.parse_security_report.return_value = raw_output
    return llm


SAMPLE_RAW = {
    "stack": "Python / FastAPI",
    "attack_surface": "REST API with JWT auth",
    "test_quality": "ADEQUATE",
    "score": 65,
    "findings": [
        {
            "id": "F1",
            "title": "SQL Injection in search",
            "severity": "CRITICAL",
            "category": "injection",
            "file": "app/search.py",
            "line": 42,
            "evidence": "raw SQL concatenation",
            "trace": "user input -> query builder -> DB",
            "exploit_steps": ["send malicious query", "extract data"],
            "recommendation": "use parameterized queries",
            "test_coverage": "untested",
            "chained_with": ["F2"],
        },
        {
            "id": "F2",
            "title": "Missing rate limiting",
            "severity": "MEDIUM",
            "category": "rate-limit",
            "file": "app/api.py",
            "line": 10,
            "evidence": "no throttle middleware",
            "trace": "",
            "exploit_steps": ["flood endpoint"],
            "recommendation": "add rate limiter",
            "test_coverage": "untested",
            "chained_with": [],
        },
    ],
    "doc_vs_reality": [
        {"claimed": "Rate limiting enabled", "status": "MISSING", "evidence": "no middleware"},
    ],
    "recommendations": ["Add rate limiting", "Fix SQL injection"],
    "non_issues": [
        {"area": "CSRF", "why_safe": "API-only, token auth", "evidence": "no browser forms"},
    ],
}


class TestParseV2Report:
    def test_valid_report(self, tmp_path: Path):
        report_file = tmp_path / "report.md"
        report_file.write_text("# Security Audit\nSome findings here.", encoding="utf-8")
        llm = _make_llm(SAMPLE_RAW)

        result = parse_v2_report(report_file, llm)

        assert isinstance(result, V2ReportData)
        assert result.stack == "Python / FastAPI"
        assert result.score == 65
        assert len(result.findings) == 2
        assert result.findings[0].id == "F1"
        assert result.findings[0].severity == "CRITICAL"
        assert result.findings[0].category == "injection"
        llm.parse_security_report.assert_called_once()

    def test_missing_file_raises(self):
        llm = _make_llm({})
        missing = Path("/nonexistent/report.md")

        with pytest.raises(FileNotFoundError, match="V2 report not found"):
            parse_v2_report(missing, llm)

    def test_empty_file_raises(self, tmp_path: Path):
        report_file = tmp_path / "empty.md"
        report_file.write_text("", encoding="utf-8")
        llm = _make_llm({})

        with pytest.raises(ValueError, match="V2 report is empty"):
            parse_v2_report(report_file, llm)

    def test_whitespace_only_file_raises(self, tmp_path: Path):
        report_file = tmp_path / "blank.md"
        report_file.write_text("   \n\n  ", encoding="utf-8")
        llm = _make_llm({})

        with pytest.raises(ValueError, match="V2 report is empty"):
            parse_v2_report(report_file, llm)


class TestRawToReportData:
    def test_valid_data(self):
        result = _raw_to_report_data(SAMPLE_RAW)

        assert result.stack == "Python / FastAPI"
        assert result.attack_surface == "REST API with JWT auth"
        assert result.test_quality == "ADEQUATE"
        assert result.score == 65
        assert len(result.findings) == 2
        assert len(result.doc_vs_reality) == 1
        assert len(result.recommendations) == 2
        assert len(result.non_issues) == 1

    def test_finding_fields(self):
        result = _raw_to_report_data(SAMPLE_RAW)
        f1 = result.findings[0]

        assert f1.id == "F1"
        assert f1.title == "SQL Injection in search"
        assert f1.severity == "CRITICAL"
        assert f1.category == "injection"
        assert f1.file == "app/search.py"
        assert f1.line == 42
        assert f1.evidence == "raw SQL concatenation"
        assert f1.exploit_steps == ["send malicious query", "extract data"]
        assert f1.recommendation == "use parameterized queries"
        assert f1.test_coverage == "untested"
        assert f1.chained_with == ["F2"]

    def test_skips_finding_without_file(self):
        raw = {
            "findings": [
                {"id": "F1", "severity": "HIGH", "file": "", "title": "no file"},
                {"id": "F2", "severity": "HIGH", "file": "app.py", "title": "has file"},
            ],
        }
        result = _raw_to_report_data(raw)

        assert len(result.findings) == 1
        assert result.findings[0].id == "F2"

    def test_skips_finding_without_severity(self):
        raw = {
            "findings": [
                {"id": "F1", "severity": "", "file": "app.py", "title": "no severity"},
                {"id": "F2", "severity": "LOW", "file": "app.py", "title": "has severity"},
            ],
        }
        result = _raw_to_report_data(raw)

        assert len(result.findings) == 1
        assert result.findings[0].id == "F2"

    def test_empty_raw(self):
        result = _raw_to_report_data({})

        assert result.stack == ""
        assert result.findings == []
        assert result.score == 0

    def test_severity_uppercased(self):
        raw = {
            "findings": [
                {"id": "F1", "severity": "high", "file": "app.py", "category": "auth"},
            ],
        }
        result = _raw_to_report_data(raw)

        assert result.findings[0].severity == "HIGH"

    def test_auto_generated_id(self):
        raw = {
            "findings": [
                {"severity": "HIGH", "file": "app.py", "category": "auth"},
            ],
        }
        result = _raw_to_report_data(raw)

        assert result.findings[0].id == "F1"

    def test_default_title(self):
        raw = {
            "findings": [
                {"severity": "HIGH", "file": "app.py", "category": "auth"},
            ],
        }
        result = _raw_to_report_data(raw)

        assert result.findings[0].title == "Untitled finding"


class TestNormalizeCategory:
    @pytest.mark.parametrize("category", [
        "auth", "injection", "rate-limit", "exposure", "config",
        "upload", "dependency", "crypto", "concurrency", "test-gap",
    ])
    def test_valid_categories_pass_through(self, category: str):
        assert _normalize_category(category) == category

    @pytest.mark.parametrize("alias,expected", [
        ("authentication", "auth"),
        ("authorization", "auth"),
        ("auth_bypass", "auth"),
        ("sql_injection", "injection"),
        ("xss", "injection"),
        ("cross-site scripting", "injection"),
        ("command_injection", "injection"),
        ("rate_limit", "rate-limit"),
        ("rate_limiting", "rate-limit"),
        ("data_exposure", "exposure"),
        ("info_leak", "exposure"),
        ("information_disclosure", "exposure"),
        ("security_headers", "config"),
        ("cors", "config"),
        ("headers", "config"),
        ("file_upload", "upload"),
        ("path_traversal", "upload"),
        ("dependencies", "dependency"),
        ("cve", "dependency"),
        ("cryptography", "crypto"),
        ("race_condition", "concurrency"),
        ("toctou", "concurrency"),
        ("test_quality", "test-gap"),
        ("test_coverage", "test-gap"),
        ("mass_assignment", "injection"),
        ("deserialization", "injection"),
        ("ssrf", "injection"),
    ])
    def test_aliases_resolved(self, alias: str, expected: str):
        assert _normalize_category(alias) == expected

    def test_unknown_defaults_to_exposure(self):
        assert _normalize_category("banana") == "exposure"

    def test_case_insensitive(self):
        assert _normalize_category("AUTH") == "auth"
        assert _normalize_category("Injection") == "injection"

    def test_strips_whitespace(self):
        assert _normalize_category("  auth  ") == "auth"

    def test_spaces_to_underscores(self):
        assert _normalize_category("rate limit") == "rate-limit"
