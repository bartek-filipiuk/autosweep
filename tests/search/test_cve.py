"""Tests for search/cve.py — CVE lookup."""

from pathlib import Path
from unittest.mock import MagicMock

from autosweep.search.base import SearchResult
from autosweep.search.cve import (
    CVEFinding,
    CVEReport,
    extract_dependencies_php,
    extract_dependencies_python,
    lookup_cves,
)


class TestExtractDependenciesPython:
    def test_requirements_txt(self, tmp_path: Path):
        (tmp_path / "requirements.txt").write_text("flask==2.3.0\nrequests>=2.28\nclick\n")
        deps = extract_dependencies_python(tmp_path)
        assert ("flask", "2.3.0") in deps
        assert any(name == "requests" for name, _ in deps)

    def test_requirements_with_comments(self, tmp_path: Path):
        (tmp_path / "requirements.txt").write_text("# comment\nflask==2.3.0\n\n  \n")
        deps = extract_dependencies_python(tmp_path)
        assert len(deps) == 1

    def test_no_requirements_file(self, tmp_path: Path):
        deps = extract_dependencies_python(tmp_path)
        assert deps == []


class TestExtractDependenciesPHP:
    def test_composer_lock(self, tmp_path: Path):
        import json
        lock_data = {
            "packages": [
                {"name": "symfony/http-kernel", "version": "v6.3.1"},
                {"name": "doctrine/orm", "version": "2.15.0"},
            ]
        }
        (tmp_path / "composer.lock").write_text(json.dumps(lock_data))
        deps = extract_dependencies_php(tmp_path)
        assert ("symfony/http-kernel", "6.3.1") in deps
        assert ("doctrine/orm", "2.15.0") in deps

    def test_version_prefix_stripped(self, tmp_path: Path):
        import json
        lock_data = {"packages": [{"name": "foo/bar", "version": "v1.2.3"}]}
        (tmp_path / "composer.lock").write_text(json.dumps(lock_data))
        deps = extract_dependencies_php(tmp_path)
        assert ("foo/bar", "1.2.3") in deps

    def test_no_lock_file(self, tmp_path: Path):
        deps = extract_dependencies_php(tmp_path)
        assert deps == []

    def test_malformed_lock(self, tmp_path: Path):
        (tmp_path / "composer.lock").write_text("{bad json!!!")
        deps = extract_dependencies_php(tmp_path)
        assert deps == []


class TestCVEFinding:
    def test_creation(self):
        f = CVEFinding(
            cve_id="CVE-2023-12345",
            package="flask",
            version="2.3.0",
            severity="HIGH",
            description="RCE in debug mode",
            url="https://nvd.nist.gov/vuln/detail/CVE-2023-12345",
        )
        assert f.cve_id == "CVE-2023-12345"
        assert f.severity == "HIGH"


class TestCVEReport:
    def test_empty_report(self):
        r = CVEReport()
        assert r.findings == []
        assert r.packages_checked == 0

    def test_to_markdown(self):
        r = CVEReport()
        r.packages_checked = 5
        r.findings.append(CVEFinding(
            cve_id="CVE-2023-99999",
            package="flask",
            version="2.3.0",
            severity="HIGH",
            description="Bad thing",
            url="https://example.com",
        ))
        md = r.to_markdown()
        assert "CVE-2023-99999" in md
        assert "flask" in md
        assert "5" in md  # packages checked

    def test_to_markdown_empty(self):
        r = CVEReport()
        r.packages_checked = 3
        md = r.to_markdown()
        assert "No CVEs found" in md
        assert "3" in md


class TestLookupCVEs:
    def test_with_search_provider(self, tmp_path: Path):
        """Should use search provider to look up CVEs."""
        (tmp_path / "requirements.txt").write_text("flask==2.3.0\n")

        provider = MagicMock()
        provider.search.return_value = [
            SearchResult(
                title="CVE-2023-12345 Flask vulnerability",
                url="https://nvd.nist.gov/vuln/detail/CVE-2023-12345",
                snippet="Flask 2.3.0 has a vulnerability allowing...",
            )
        ]

        report = lookup_cves(tmp_path, provider, language="python")
        assert report.packages_checked >= 1
        assert len(report.findings) >= 1
        assert report.findings[0].cve_id == "CVE-2023-12345"

    def test_no_dependencies(self, tmp_path: Path):
        """Should handle repos with no lockfiles."""
        provider = MagicMock()
        report = lookup_cves(tmp_path, provider, language="python")
        assert report.packages_checked == 0
        assert report.findings == []

    def test_search_query_format(self, tmp_path: Path):
        """Search queries should contain package name, not source code."""
        (tmp_path / "requirements.txt").write_text("django==4.2.0\n")

        provider = MagicMock()
        provider.search.return_value = []

        lookup_cves(tmp_path, provider, language="python")

        # Verify the search query contains the package name
        call_args = provider.search.call_args[0][0]
        assert "django" in call_args
        assert "CVE" in call_args or "vulnerability" in call_args
