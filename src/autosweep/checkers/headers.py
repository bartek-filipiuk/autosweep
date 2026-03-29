"""Security headers checker — static analysis for missing security headers."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from autosweep.checkers.base import CheckerFinding, SecurityChecker

log = logging.getLogger(__name__)


class SecurityHeadersChecker(SecurityChecker):
    """Check for missing or misconfigured security headers.

    Detects:
    - Missing CSP configuration
    - Wildcard CORS origins
    - Missing X-Frame-Options
    - Missing HSTS settings
    - Missing cookie security flags
    """

    @property
    def name(self) -> str:
        return "security_headers"

    @property
    def categories(self) -> list[str]:
        return ["config"]

    def can_auto_fix(self) -> bool:
        return False

    def check(self, repo: Path, source_files: dict[str, str]) -> list[CheckerFinding]:
        findings: list[CheckerFinding] = []
        framework = _detect_framework(source_files)

        if framework == "django":
            findings.extend(self._check_django(source_files))
        elif framework == "flask":
            findings.extend(self._check_flask(source_files))
        elif framework == "fastapi":
            findings.extend(self._check_fastapi(source_files))

        return findings

    def _check_django(self, source_files: dict[str, str]) -> list[CheckerFinding]:
        findings: list[CheckerFinding] = []
        settings_files = {
            p: c for p, c in source_files.items() if p.endswith("settings.py") or "/settings/" in p
        }

        if not settings_files:
            return findings

        for file_path, content in settings_files.items():
            # HSTS
            if "SECURE_HSTS_SECONDS" not in content:
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="MEDIUM",
                        category="config",
                        file=file_path,
                        line=None,
                        description="Missing HSTS configuration (SECURE_HSTS_SECONDS)",
                        evidence="SECURE_HSTS_SECONDS not found in settings",
                        recommendation="Add SECURE_HSTS_SECONDS = 31536000 to settings",
                    )
                )

            # X-Frame-Options
            if "X_FRAME_OPTIONS" not in content:
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="MEDIUM",
                        category="config",
                        file=file_path,
                        line=None,
                        description="Missing X-Frame-Options configuration",
                        evidence="X_FRAME_OPTIONS not found in settings",
                        recommendation="Add X_FRAME_OPTIONS = 'DENY' to settings",
                    )
                )

            # CSRF cookie secure
            if "CSRF_COOKIE_SECURE" not in content or _has_false_setting(
                content, "CSRF_COOKIE_SECURE"
            ):
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="HIGH",
                        category="config",
                        file=file_path,
                        line=_find_line(content, "CSRF_COOKIE_SECURE"),
                        description="CSRF cookie not marked as secure",
                        evidence="CSRF_COOKIE_SECURE is missing or False",
                        recommendation="Set CSRF_COOKIE_SECURE = True",
                    )
                )

            # Session cookie secure
            if "SESSION_COOKIE_SECURE" not in content or _has_false_setting(
                content, "SESSION_COOKIE_SECURE"
            ):
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="HIGH",
                        category="config",
                        file=file_path,
                        line=_find_line(content, "SESSION_COOKIE_SECURE"),
                        description="Session cookie not marked as secure",
                        evidence="SESSION_COOKIE_SECURE is missing or False",
                        recommendation="Set SESSION_COOKIE_SECURE = True",
                    )
                )

            # Wildcard CORS
            cors_match = re.search(r'CORS_ALLOWED_ORIGINS\s*=\s*\[.*["\']?\*["\']?', content)
            if cors_match:
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="HIGH",
                        category="config",
                        file=file_path,
                        line=_find_line(content, "CORS_ALLOWED_ORIGINS"),
                        description="CORS allows wildcard origin",
                        evidence="CORS_ALLOWED_ORIGINS contains '*'",
                        recommendation="Replace wildcard with specific allowed origins",
                    )
                )
            cors_all = re.search(r"CORS_ALLOW_ALL_ORIGINS\s*=\s*True", content)
            if cors_all:
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="HIGH",
                        category="config",
                        file=file_path,
                        line=_find_line(content, "CORS_ALLOW_ALL_ORIGINS"),
                        description="CORS allows all origins",
                        evidence="CORS_ALLOW_ALL_ORIGINS = True",
                        recommendation=(
                            "Set CORS_ALLOW_ALL_ORIGINS = False "
                            "and use CORS_ALLOWED_ORIGINS"
                        ),
                    )
                )

        return findings

    def _check_flask(self, source_files: dict[str, str]) -> list[CheckerFinding]:
        findings: list[CheckerFinding] = []
        has_talisman = any(
            "flask_talisman" in c or "flask-talisman" in c for c in source_files.values()
        )

        if not has_talisman:
            # Find main app file
            app_file = _find_flask_app(source_files)
            if app_file:
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="MEDIUM",
                        category="config",
                        file=app_file,
                        line=None,
                        description="No Flask-Talisman for security headers",
                        evidence="flask_talisman not imported in any file",
                        recommendation="Install and configure flask-talisman for CSP, HSTS, etc.",
                    )
                )

        # Check for wildcard CORS in Flask-CORS
        for file_path, content in source_files.items():
            cors_match = re.search(r'CORS\(.*origins\s*=\s*["\']?\*["\']?', content)
            if cors_match:
                findings.append(
                    CheckerFinding(
                        checker=self.name,
                        severity="HIGH",
                        category="config",
                        file=file_path,
                        line=_find_line(content, "CORS("),
                        description="Flask-CORS allows wildcard origin",
                        evidence="CORS configured with origins='*'",
                        recommendation="Replace wildcard with specific origins list",
                    )
                )

        return findings

    def _check_fastapi(self, source_files: dict[str, str]) -> list[CheckerFinding]:
        findings: list[CheckerFinding] = []

        for file_path, content in source_files.items():
            # Wildcard CORS in CORSMiddleware
            if "CORSMiddleware" in content:
                wildcard = re.search(r'allow_origins\s*=\s*\[.*["\']?\*["\']?', content)
                if wildcard:
                    findings.append(
                        CheckerFinding(
                            checker=self.name,
                            severity="HIGH",
                            category="config",
                            file=file_path,
                            line=_find_line(content, "allow_origins"),
                            description="FastAPI CORS allows wildcard origin",
                            evidence="CORSMiddleware configured with allow_origins=['*']",
                            recommendation="Replace '*' with specific allowed origins",
                        )
                    )

        return findings


def _detect_framework(source_files: dict[str, str]) -> str:
    """Detect the Python web framework from source files."""
    all_content = "\n".join(source_files.values())
    if "django" in all_content.lower() or any(p.endswith("settings.py") for p in source_files):
        return "django"
    if "flask" in all_content.lower() or "Flask(" in all_content:
        return "flask"
    if "fastapi" in all_content.lower() or "FastAPI(" in all_content:
        return "fastapi"
    return ""


def _find_flask_app(source_files: dict[str, str]) -> str:
    """Find the Flask application file."""
    for path, content in source_files.items():
        if "Flask(__name__)" in content or "Flask(" in content:
            return path
    for path in source_files:
        if path.endswith("app.py") or path.endswith("__init__.py"):
            return path
    return ""


def _has_false_setting(content: str, setting: str) -> bool:
    """Check if a Django setting is explicitly set to False."""
    return bool(re.search(rf"{setting}\s*=\s*False", content))


def _find_line(content: str, pattern: str) -> int | None:
    """Find the line number of the first occurrence of a pattern."""
    for i, line in enumerate(content.splitlines(), 1):
        if pattern in line:
            return i
    return None
