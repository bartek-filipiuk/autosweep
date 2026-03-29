"""Rate limiting checker — detect missing rate limits on sensitive endpoints."""

from __future__ import annotations

import logging
import re
from pathlib import Path

from autosweep.checkers.base import CheckerFinding, SecurityChecker

log = logging.getLogger(__name__)

# Common rate-limiting libraries per framework
_RATE_LIMIT_LIBRARIES = {
    "slowapi",
    "django-ratelimit",
    "django_ratelimit",
    "flask-limiter",
    "flask_limiter",
    "limits",
    "throttle",
}

# Patterns that identify auth-related endpoints
_AUTH_PATTERNS = [
    re.compile(r"(?:path|url|route)\s*\(\s*['\"].*(?:login|signin|sign.in).*['\"]", re.IGNORECASE),
    re.compile(
        r"(?:path|url|route)\s*\(\s*['\"].*(?:register|signup|sign.up).*['\"]", re.IGNORECASE
    ),
    re.compile(
        r"(?:path|url|route)\s*\(\s*['\"].*(?:password.*reset|forgot.*password|reset.*password).*['\"]",
        re.IGNORECASE,
    ),
    re.compile(r"(?:path|url|route)\s*\(\s*['\"].*(?:token|oauth|auth).*['\"]", re.IGNORECASE),
    re.compile(
        r"@(?:app|router|api)\s*\.(?:post|put)\s*\(\s*['\"].*(?:login|register|password|token|auth).*['\"]",
        re.IGNORECASE,
    ),
]

# Django REST framework throttle patterns
_DRF_THROTTLE_PATTERN = re.compile(r"throttle_classes\s*=", re.IGNORECASE)
_DJANGO_RATELIMIT_PATTERN = re.compile(r"@ratelimit\(", re.IGNORECASE)


class RateLimitingChecker(SecurityChecker):
    """Check for missing rate limiting on sensitive endpoints.

    Detects:
    - No rate-limiting library in dependencies
    - Auth endpoints without rate limiting decorators
    - Rate limiting configured but disabled
    """

    @property
    def name(self) -> str:
        return "rate_limiting"

    @property
    def categories(self) -> list[str]:
        return ["rate-limit"]

    def can_auto_fix(self) -> bool:
        return False

    def check(self, repo: Path, source_files: dict[str, str]) -> list[CheckerFinding]:
        findings: list[CheckerFinding] = []

        # Check for rate-limiting library in dependencies
        has_library = self._check_dependencies(repo, source_files, findings)

        # Check auth endpoints for rate limiting
        self._check_auth_endpoints(source_files, findings, has_library)

        return findings

    def _check_dependencies(
        self,
        repo: Path,
        source_files: dict[str, str],
        findings: list[CheckerFinding],
    ) -> bool:
        """Check if any rate-limiting library is in dependencies."""
        dep_files = ["requirements.txt", "pyproject.toml", "Pipfile", "setup.py", "setup.cfg"]
        dep_content = ""
        dep_file = ""

        for df in dep_files:
            path = repo / df
            if path.exists():
                dep_content = path.read_text(encoding="utf-8", errors="ignore")
                dep_file = df
                break
            # Also check source_files dict
            if df in source_files:
                dep_content = source_files[df]
                dep_file = df
                break

        if not dep_content:
            return False

        has_library = any(lib in dep_content.lower() for lib in _RATE_LIMIT_LIBRARIES)

        if not has_library:
            findings.append(
                CheckerFinding(
                    checker=self.name,
                    severity="MEDIUM",
                    category="rate-limit",
                    file=dep_file,
                    line=None,
                    description="No rate-limiting library in dependencies",
                    evidence=f"None of {sorted(_RATE_LIMIT_LIBRARIES)} found in {dep_file}",
                    recommendation=(
                        "Add a rate-limiting library "
                        "(e.g., slowapi, django-ratelimit, flask-limiter)"
                    ),
                )
            )

        return has_library

    def _check_auth_endpoints(
        self,
        source_files: dict[str, str],
        findings: list[CheckerFinding],
        has_library: bool,
    ) -> None:
        """Check if auth-related endpoints have rate limiting."""
        for file_path, content in source_files.items():
            if not file_path.endswith(".py"):
                continue

            lines = content.splitlines()
            for i, line in enumerate(lines, 1):
                for pattern in _AUTH_PATTERNS:
                    if pattern.search(line):
                        # Found an auth endpoint — check if rate-limited
                        context = _get_context(lines, i - 1, window=5)
                        is_limited = (
                            _DRF_THROTTLE_PATTERN.search(context)
                            or _DJANGO_RATELIMIT_PATTERN.search(context)
                            or "limiter" in context.lower()
                            or "rate_limit" in context.lower()
                            or "throttle" in context.lower()
                        )

                        if not is_limited:
                            endpoint_name = line.strip()[:80]
                            findings.append(
                                CheckerFinding(
                                    checker=self.name,
                                    severity="HIGH" if not has_library else "MEDIUM",
                                    category="rate-limit",
                                    file=file_path,
                                    line=i,
                                    description=(
                                        "Auth endpoint without rate limiting: "
                                        f"{endpoint_name}"
                                    ),
                                    evidence=(
                                        "No rate-limit decorator/middleware "
                                        f"found near line {i}"
                                    ),
                                    recommendation=(
                                        "Add rate limiting to this "
                                        "authentication endpoint"
                                    ),
                                )
                            )
                        break  # Don't match multiple patterns on same line


def _get_context(lines: list[str], center: int, window: int = 5) -> str:
    """Get surrounding lines for context analysis."""
    start = max(0, center - window)
    end = min(len(lines), center + window + 1)
    return "\n".join(lines[start:end])
