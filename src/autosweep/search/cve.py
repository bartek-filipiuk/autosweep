"""CVE lookup — extract dependencies and search for known vulnerabilities."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from autosweep.search.base import SearchProvider

log = logging.getLogger(__name__)

_CVE_PATTERN = re.compile(r"CVE-\d{4}-\d{4,}")


@dataclass
class CVEFinding:
    """A single CVE finding."""

    cve_id: str
    package: str
    version: str
    severity: str
    description: str
    url: str


@dataclass
class CVEReport:
    """Aggregated CVE report."""

    findings: list[CVEFinding] = field(default_factory=list)
    packages_checked: int = 0

    def to_markdown(self) -> str:
        lines = ["## CVE Check", ""]
        lines.append(f"Packages checked: {self.packages_checked}")
        lines.append("")

        if not self.findings:
            lines.append("No CVEs found.")
            lines.append("")
        else:
            lines.extend([
                "| CVE ID | Package | Version | Severity | Description |",
                "|--------|---------|---------|----------|-------------|",
            ])
            for f in self.findings:
                desc = f.description[:80] + "..." if len(f.description) > 80 else f.description
                lines.append(
                    f"| [{f.cve_id}]({f.url}) | {f.package} | {f.version} | {f.severity} | {desc} |"
                )
            lines.append("")

        return "\n".join(lines)


def extract_dependencies_python(repo: Path) -> list[tuple[str, str]]:
    """Extract (package, version) pairs from Python lockfiles."""
    deps: list[tuple[str, str]] = []

    req_file = repo / "requirements.txt"
    if req_file.exists():
        for line in req_file.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            # Parse "package==version" or "package>=version"
            match = re.match(r"([a-zA-Z0-9_.-]+)\s*[=><!]+\s*([0-9][0-9a-zA-Z.*-]*)", line)
            if match:
                deps.append((match.group(1).lower(), match.group(2)))
            elif re.match(r"[a-zA-Z0-9_.-]+$", line):
                deps.append((line.lower(), "unknown"))

    return deps


def extract_dependencies_php(repo: Path) -> list[tuple[str, str]]:
    """Extract (package, version) pairs from composer.lock."""
    deps: list[tuple[str, str]] = []

    lock_file = repo / "composer.lock"
    if not lock_file.exists():
        return deps

    try:
        data = json.loads(lock_file.read_text())
    except (json.JSONDecodeError, UnicodeDecodeError):
        log.warning("Failed to parse composer.lock")
        return deps

    for pkg in data.get("packages", []):
        name = pkg.get("name", "")
        version = pkg.get("version", "unknown")
        # Strip "v" prefix
        if version.startswith("v"):
            version = version[1:]
        if name:
            deps.append((name, version))

    return deps


def lookup_cves(
    repo: Path,
    provider: SearchProvider,
    language: str,
) -> CVEReport:
    """Look up CVEs for dependencies in the repository."""
    report = CVEReport()

    # Extract dependencies based on language
    if language == "python":
        deps = extract_dependencies_python(repo)
    elif language == "php":
        deps = extract_dependencies_php(repo)
    else:
        deps = extract_dependencies_python(repo) + extract_dependencies_php(repo)

    report.packages_checked = len(deps)

    for package, version in deps:
        if version == "unknown":
            continue

        query = f"CVE {package} {version} vulnerability security"
        results = provider.search(query)

        for result in results:
            # Extract CVE IDs from results
            cve_matches = _CVE_PATTERN.findall(
                result.title + " " + result.snippet
            )
            for cve_id in cve_matches:
                # Determine severity from snippet
                severity = _guess_severity(result.snippet)
                report.findings.append(CVEFinding(
                    cve_id=cve_id,
                    package=package,
                    version=version,
                    severity=severity,
                    description=result.snippet[:200],
                    url=result.url,
                ))

    # Deduplicate by CVE ID
    seen: set[str] = set()
    unique: list[CVEFinding] = []
    for f in report.findings:
        if f.cve_id not in seen:
            seen.add(f.cve_id)
            unique.append(f)
    report.findings = unique

    return report


def _guess_severity(text: str) -> str:
    """Guess CVE severity from search result text."""
    text_lower = text.lower()
    if any(w in text_lower for w in ("critical", "rce", "remote code execution")):
        return "CRITICAL"
    if any(w in text_lower for w in ("high", "injection", "bypass")):
        return "HIGH"
    if any(w in text_lower for w in ("medium", "moderate")):
        return "MEDIUM"
    return "LOW"
