"""Tests for append_verification_section in reporter."""

from __future__ import annotations

from autosweep.core.reporter import append_verification_section


class TestAppendVerificationSection:
    def test_appends_verification_markdown(self) -> None:
        report = "# Autosweep Report\n\nSome content."
        verification_md = "## V2 Finding Verification\n\n**Total findings**: 2"
        result = append_verification_section(report, verification_md)
        assert result.startswith("# Autosweep Report")
        assert "## V2 Finding Verification" in result
        assert "**Total findings**: 2" in result
        # Sections separated by double newline
        assert "\n\n## V2 Finding Verification" in result

    def test_with_empty_verification(self) -> None:
        report = "# Autosweep Report\n\nSome content."
        result = append_verification_section(report, "")
        assert result == report + "\n\n"

    def test_with_empty_report(self) -> None:
        verification_md = "## V2 Finding Verification\n\nNo findings."
        result = append_verification_section("", verification_md)
        assert result == "\n\n## V2 Finding Verification\n\nNo findings."
