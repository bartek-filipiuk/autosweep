"""V2 security audit report parser."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from autosweep.llm.base import LLMProvider

log = logging.getLogger(__name__)


@dataclass
class V2Finding:
    """A single finding extracted from a V2 report."""

    id: str
    title: str
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    category: str  # auth, injection, rate-limit, exposure, config, etc.
    file: str
    line: int | None = None
    evidence: str = ""
    trace: str = ""
    exploit_steps: list[str] = field(default_factory=list)
    recommendation: str = ""
    test_coverage: str = ""  # tested / untested / insufficient
    chained_with: list[str] = field(default_factory=list)


@dataclass
class V2ReportData:
    """Structured data extracted from a V2 markdown report."""

    stack: str = ""
    attack_surface: str = ""
    findings: list[V2Finding] = field(default_factory=list)
    doc_vs_reality: list[dict[str, str]] = field(default_factory=list)
    test_quality: str = ""  # STRONG / ADEQUATE / WEAK / UNRELIABLE
    recommendations: list[str] = field(default_factory=list)
    non_issues: list[dict[str, str]] = field(default_factory=list)
    score: int = 0


_EXTRACTION_PROMPT = (  # noqa: E501
    "You are a structured data extractor. "
    "Parse the following security audit report (markdown) "
    "and extract ALL findings and metadata into JSON.\n\n"
    "Return ONLY valid JSON with this structure:\n"
    '{"stack": "...", "attack_surface": "...", '
    '"test_quality": "STRONG|ADEQUATE|WEAK|UNRELIABLE", '
    '"score": 0, '
    '"findings": [{"id": "F1", "title": "...", '
    '"severity": "CRITICAL|HIGH|MEDIUM|LOW", '
    '"category": "auth|injection|rate-limit|exposure|config|'
    'upload|dependency|crypto|concurrency|test-gap", '
    '"file": "path/to/file.py", "line": 42, '
    '"evidence": "...", "trace": "Source->Sink", '
    '"exploit_steps": ["step 1"], '
    '"recommendation": "...", '
    '"test_coverage": "tested|untested|insufficient", '
    '"chained_with": ["F2"]}], '
    '"doc_vs_reality": [{"claimed": "...", '
    '"status": "IMPLEMENTED|PARTIAL|MISSING|INCORRECT", '
    '"evidence": "..."}], '
    '"recommendations": ["..."], '
    '"non_issues": [{"area": "...", "why_safe": "...", '
    '"evidence": "..."}]}\n\n'
    "If a field is not present, use empty string or empty list. "
    '"file" and "severity" are REQUIRED for findings. '
    "Skip findings without a file path. "
    "Map categories to the closest match."
)


def parse_v2_report(report_path: Path, llm: LLMProvider) -> V2ReportData:
    """Parse a V2 security audit markdown report into structured data.

    Args:
        report_path: Path to the V2 markdown report file.
        llm: LLM provider for parsing the freeform markdown.

    Returns:
        V2ReportData with extracted findings and metadata.

    Raises:
        FileNotFoundError: If report_path doesn't exist.
        ValueError: If the report cannot be parsed.
    """
    if not report_path.exists():
        raise FileNotFoundError(f"V2 report not found: {report_path}")

    report_content = report_path.read_text(encoding="utf-8")
    if not report_content.strip():
        raise ValueError("V2 report is empty")

    raw = llm.parse_security_report(report_content)
    return _raw_to_report_data(raw)


def _raw_to_report_data(raw: dict[str, Any]) -> V2ReportData:
    """Convert raw LLM JSON output to V2ReportData, with validation."""
    findings: list[V2Finding] = []
    for f in raw.get("findings", []):
        # file and severity are required
        file_val = f.get("file", "")
        severity = f.get("severity", "")
        if not file_val or not severity:
            log.warning("Skipping finding without file or severity: %s", f.get("id", "?"))
            continue

        findings.append(
            V2Finding(
                id=f.get("id", f"F{len(findings) + 1}"),
                title=f.get("title", "Untitled finding"),
                severity=severity.upper(),
                category=_normalize_category(f.get("category", "")),
                file=file_val,
                line=f.get("line"),
                evidence=f.get("evidence", ""),
                trace=f.get("trace", ""),
                exploit_steps=f.get("exploit_steps", []),
                recommendation=f.get("recommendation", ""),
                test_coverage=f.get("test_coverage", ""),
                chained_with=f.get("chained_with", []),
            )
        )

    return V2ReportData(
        stack=raw.get("stack", ""),
        attack_surface=raw.get("attack_surface", ""),
        findings=findings,
        doc_vs_reality=raw.get("doc_vs_reality", []),
        test_quality=raw.get("test_quality", ""),
        recommendations=raw.get("recommendations", []),
        non_issues=raw.get("non_issues", []),
        score=raw.get("score", 0),
    )


_VALID_CATEGORIES = {
    "auth",
    "injection",
    "rate-limit",
    "exposure",
    "config",
    "upload",
    "dependency",
    "crypto",
    "concurrency",
    "test-gap",
}

_CATEGORY_ALIASES = {
    "authentication": "auth",
    "authorization": "auth",
    "auth_bypass": "auth",
    "sql_injection": "injection",
    "xss": "injection",
    "cross-site_scripting": "injection",
    "command_injection": "injection",
    "rate_limit": "rate-limit",
    "rate_limiting": "rate-limit",
    "data_exposure": "exposure",
    "info_leak": "exposure",
    "information_disclosure": "exposure",
    "security_headers": "config",
    "cors": "config",
    "headers": "config",
    "file_upload": "upload",
    "path_traversal": "upload",
    "dependencies": "dependency",
    "cve": "dependency",
    "cryptography": "crypto",
    "race_condition": "concurrency",
    "toctou": "concurrency",
    "test_quality": "test-gap",
    "test_coverage": "test-gap",
    "mass_assignment": "injection",
    "deserialization": "injection",
    "ssrf": "injection",
}


def _normalize_category(category: str) -> str:
    """Normalize a category string to one of the valid V2 categories."""
    cat = category.lower().strip().replace(" ", "_")
    if cat in _VALID_CATEGORIES:
        return cat
    if cat in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[cat]
    log.warning("Unknown category '%s', defaulting to 'exposure'", category)
    return "exposure"
