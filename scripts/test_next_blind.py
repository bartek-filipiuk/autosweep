#!/usr/bin/env python3
"""Blind security test for drupal/next module on existing ddev instance.

Usage:
    cd autosweep && python scripts/test_next_blind.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from autosweep.exploit.configs import get_drupal_common_exploits
from autosweep.exploit.report import ReportContext, generate_html_report
from autosweep.exploit.suite import ExploitRunResult, ExploitSuite
from autosweep.exploit.tests import (
    AccessBypassTest,
    CSRFExploitTest,
    ExploitResult,
    ExploitTest,
    InfoDisclosureTest,
    OpenRedirectTest,
    SQLInjectionTest,
    SSTITest,
    XSSExploitTest,
)
from autosweep.modes.security import SecurityFinding

BASE_URL = "https://exploit-test.ddev.site"
MODULE_NAME = "next"
DDEV_DIR = Path("/tmp/exploit-test-qh483xtd")


class PostAccessBypassTest(ExploitTest):
    """Access bypass via POST — anonymous POST to restricted endpoint.

    Drupal endpoints that require authentication should return 403.
    If they process the request (returning 200, 422, 500, etc.),
    it's an access bypass because the anonymous user can interact
    with the endpoint.
    """

    category = "access_bypass"

    def __init__(
        self,
        path: str,
        post_body: dict | None = None,
        description: str = "",
    ):
        self.path = path
        self.post_body = post_body or {}
        self.description = description or (
            f"POST access bypass on {path}"
        )

    def run(self, base_url: str, browser) -> ExploitResult:
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        try:
            resp = page.request.post(
                f"{base_url}/{self.path.lstrip('/')}",
                data=json.dumps(self.post_body),
                headers={"Content-Type": "application/json"},
                timeout=15000,
            )
            status = resp.status
            body = resp.text()
        except Exception:
            status = 0
            body = ""
        finally:
            page.close()
            context.close()

        # The endpoint processes the request instead of denying
        # access. Status 403 = properly secured. Anything else
        # (200, 422, 500) = access bypass.
        exploited = status != 0 and status != 403
        evidence_parts = [f"status={status}"]
        if exploited and body:
            # Truncate response for evidence
            evidence_parts.append(f"body={body[:200]}")
        return ExploitResult(
            exploited=exploited,
            category=self.category,
            description=self.description,
            evidence=", ".join(evidence_parts),
        )


class JsonEndpointInfoLeak(ExploitTest):
    """Information disclosure via JSON error responses.

    Checks if error responses from JSON endpoints leak internal
    information (stack traces, class names, file paths).
    """

    category = "info_disclosure"

    _LEAK_PATTERNS = [
        "Exception",
        "\\Drupal\\",
        "/var/www/",
        "stack trace",
        "SQLSTATE",
    ]

    def __init__(self, path: str, post_body: dict | None = None):
        self.path = path
        self.post_body = post_body or {}
        self.description = f"JSON error info leak on {path}"

    def run(self, base_url: str, browser) -> ExploitResult:
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        try:
            resp = page.request.post(
                f"{base_url}/{self.path.lstrip('/')}",
                data=json.dumps(self.post_body),
                headers={"Content-Type": "application/json"},
                timeout=15000,
            )
            body = resp.text()
        except Exception:
            body = ""
        finally:
            page.close()
            context.close()

        leaked = [p for p in self._LEAK_PATTERNS if p in body]
        return ExploitResult(
            exploited=len(leaked) > 0,
            category=self.category,
            description=self.description,
            evidence=(
                f"leaked: {', '.join(leaked)}" if leaked
                else "not_exploited"
            ),
        )


def build_blind_suite() -> ExploitSuite:
    """Build exploit suite for blind testing of drupal/next module."""
    suite = ExploitSuite()

    # ── POST access bypass: anonymous can call API endpoints ─
    suite.add_tests([
        PostAccessBypassTest(
            path="next/draft-url?_format=json",
            post_body={"path": "/node/1", "timestamp": "9999999999", "secret": "x"},
            description="Anonymous POST to /next/draft-url (should be 403)",
        ),
        PostAccessBypassTest(
            path="next/preview-url?_format=json",
            post_body={"path": "/", "timestamp": "9999999999", "secret": "x"},
            description="Anonymous POST to /next/preview-url (should be 403)",
        ),
        PostAccessBypassTest(
            path="next/draft-url?_format=json",
            post_body={},
            description="Anonymous POST empty body to /next/draft-url",
        ),
    ])

    # ── GET access bypass: admin routes ──────────────────────
    suite.add_tests([
        AccessBypassTest(
            path="admin/config/services/next/settings",
            expected_status=403,
        ),
        AccessBypassTest(
            path="admin/config/services/next",
            expected_status=403,
        ),
    ])

    # ── Info leaks via JSON error responses ──────────────────
    suite.add_tests([
        JsonEndpointInfoLeak(
            path="next/draft-url?_format=json",
            post_body={"path": "../../../../etc/passwd"},
        ),
        JsonEndpointInfoLeak(
            path="next/draft-url?_format=json",
            post_body={
                "path": "/",
                "timestamp": "abc",
                "secret": "x",
            },
        ),
    ])

    # ── CSRF: state-changing POST without token ──────────────
    suite.add_tests([
        CSRFExploitTest(
            path="next/draft-url?_format=json",
            form_data={
                "path": "/node/1",
                "timestamp": "9999999999",
            },
        ),
    ])

    # ── XSS: reflected via URL params ────────────────────────
    suite.add_tests([
        XSSExploitTest(
            path="next/draft-url",
            payload='<script>alert(1)</script>',
        ),
    ])

    # ── SQLi via query params ────────────────────────────────
    suite.add_tests([
        SQLInjectionTest(
            path="next/draft-url",
            param="path",
        ),
    ])

    # ── Module file exposure ─────────────────────────────────
    suite.add_tests([
        InfoDisclosureTest(
            path="modules/contrib/next/composer.json",
            body_patterns=[r'"name"\s*:\s*"drupal/next"'],
        ),
    ])

    # ── Drupal common exploits ───────────────────────────────
    suite.add_tests(get_drupal_common_exploits())

    return suite


def run_exploits(suite: ExploitSuite) -> ExploitRunResult:
    """Run exploit suite with Playwright against live instance."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.exit(
            "playwright not installed. "
            "pip install playwright && playwright install chromium"
        )

    print(f"Running {suite.test_count} exploit tests against {BASE_URL}...")
    print()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        result = suite.run_all(BASE_URL, browser)
        browser.close()

    result.module_name = MODULE_NAME
    result.framework = "drupal"
    return result


def build_findings(result: ExploitRunResult) -> list[SecurityFinding]:
    """Convert exploit results to SecurityFinding objects."""
    findings: list[SecurityFinding] = []
    for r in result.results:
        if not r.exploited:
            continue
        if r.category == "access_bypass":
            severity = "HIGH"
        elif r.category in ("missing_header", "info_disclosure"):
            severity = "MEDIUM"
        else:
            severity = "HIGH"
        findings.append(SecurityFinding(
            severity=severity,
            category=r.category,
            file=f"next module",
            description=f"{r.description}: {r.evidence[:120]}",
            status="confirmed",
        ))
    return findings


def main() -> None:
    start = time.time()

    suite = build_blind_suite()
    result = run_exploits(suite)
    elapsed = time.time() - start

    # ── Print results ────────────────────────────────────────
    total_vulns = sum(1 for r in result.results if r.exploited)
    print(f"{'=' * 60}")
    print(f"RESULTS: {total_vulns} vulnerabilities in "
          f"{len(result.results)} tests ({elapsed:.1f}s)")
    print(f"{'=' * 60}")

    for r in result.results:
        if r.exploited:
            print(f" !! [{r.category}] {r.description}")
            print(f"      evidence: {r.evidence[:200]}")
        else:
            print(f"    [{r.category}] {r.description}")

    # ── Generate enhanced HTML report ────────────────────────
    findings = build_findings(result)
    context = ReportContext(
        security_findings=findings if findings else None,
        mode="blind-security-audit",
        repo_path=str(DDEV_DIR),
        branch_name="exploit-test",
    )
    html = generate_html_report(result, context)

    report_path = DDEV_DIR / "next-security-audit.html"
    report_path.write_text(html)
    print(f"\nHTML report: {report_path}")


if __name__ == "__main__":
    main()
