#!/usr/bin/env python3
"""Run exploit suite against disable_login module on exploit-test ddev."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from playwright.sync_api import sync_playwright

from autosweep.exploit.configs import get_disable_login_exploits, get_drupal_common_exploits
from autosweep.exploit.report import generate_html_report, save_html_report
from autosweep.exploit.suite import ExploitSuite

BASE_URL = "https://exploit-test.ddev.site"


def main():
    suite = ExploitSuite()

    # Module-specific exploits
    module_tests = get_disable_login_exploits()
    suite.add_tests(module_tests)

    # Framework-level exploits (Drupal common)
    fw_tests = get_drupal_common_exploits()
    suite.add_tests(fw_tests)

    print(f"Loaded {suite.test_count} exploit tests:")
    for t in module_tests + fw_tests:
        print(f"  - [{t.category}] {t.description}")

    print("\nRunning exploits...")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        result = suite.run_all(BASE_URL, browser)
        browser.close()

    result.module_name = "disable_login"
    result.framework = "drupal"

    print("\n" + "=" * 60)
    print("RESULTS:")
    print("=" * 60)
    total_vulns = 0
    for key, val in sorted(result.counts.items()):
        status = "VULNERABLE" if val > 0 else "SAFE"
        print(f"  {key}: {val} ({status})")
        total_vulns += val

    print(f"\n  Total exploits: {total_vulns} / {len(result.results)} tests")

    print("\n  Details:")
    for r in result.results:
        mark = "X" if r.exploited else "."
        print(f"    [{mark}] {r.description}")
        if r.exploited:
            print(f"        Evidence: {r.evidence}")

    # Generate HTML report
    html = generate_html_report(result)
    output_dir = Path(__file__).resolve().parent.parent
    report_path = save_html_report(html, output_dir)
    print(f"\n  HTML report: {report_path}")


if __name__ == "__main__":
    main()
