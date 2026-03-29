"""Tests for v2/mapper.py — V2 to Autosweep category mapping."""

from __future__ import annotations

import pytest

from autosweep.v2.mapper import (
    AUTOSWEEP_TO_V2,
    V2_TO_AUTOSWEEP,
    get_unmapped_categories,
    identify_gaps,
    map_v2_finding,
)
from autosweep.v2.parser import V2Finding


def _make_finding(category: str, **kwargs) -> V2Finding:
    """Create a minimal V2Finding with the given category."""
    defaults = {
        "id": "F1",
        "title": "Test finding",
        "severity": "HIGH",
        "file": "app.py",
    }
    defaults.update(kwargs)
    return V2Finding(category=category, **defaults)


class TestMapV2Finding:
    def test_auth_maps_to_auth_bypass(self):
        result = map_v2_finding(_make_finding("auth"))
        assert result == ["auth_bypass"]

    def test_injection_maps_to_multiple(self):
        result = map_v2_finding(_make_finding("injection"))
        assert "injection" in result
        assert "xss" in result
        assert "ssrf" in result
        assert "deserialization" in result
        assert "mass_assignment" in result

    def test_rate_limit_maps_to_rate_limiting(self):
        result = map_v2_finding(_make_finding("rate-limit"))
        assert result == ["rate_limiting"]

    def test_exposure_maps_to_info_leak(self):
        result = map_v2_finding(_make_finding("exposure"))
        assert result == ["info_leak"]

    def test_config_maps_to_security_headers(self):
        result = map_v2_finding(_make_finding("config"))
        assert result == ["security_headers"]

    def test_upload_maps_to_path_traversal(self):
        result = map_v2_finding(_make_finding("upload"))
        assert result == ["path_traversal"]

    def test_dependency_maps_to_empty(self):
        result = map_v2_finding(_make_finding("dependency"))
        assert result == []

    def test_crypto_maps_to_crypto(self):
        result = map_v2_finding(_make_finding("crypto"))
        assert result == ["crypto"]

    def test_concurrency_maps_to_race_condition(self):
        result = map_v2_finding(_make_finding("concurrency"))
        assert result == ["race_condition"]

    def test_test_gap_maps_to_empty(self):
        result = map_v2_finding(_make_finding("test-gap"))
        assert result == []

    def test_unknown_category_returns_empty(self):
        result = map_v2_finding(_make_finding("banana"))
        assert result == []


class TestIdentifyGaps:
    def test_finds_unmapped_categories(self):
        findings = [
            _make_finding("rate-limit", id="F1"),
            _make_finding("config", id="F2"),
            _make_finding("auth", id="F3"),
        ]
        gaps = identify_gaps(findings)
        assert "rate-limit" in gaps
        assert "config" in gaps
        assert "auth" not in gaps

    def test_fully_mapped_findings_returns_empty(self):
        findings = [
            _make_finding("auth", id="F1"),
            _make_finding("injection", id="F2"),
            _make_finding("crypto", id="F3"),
        ]
        gaps = identify_gaps(findings)
        assert gaps == []

    def test_empty_findings_returns_empty(self):
        assert identify_gaps([]) == []

    def test_all_gap_categories(self):
        findings = [
            _make_finding("rate-limit", id="F1"),
            _make_finding("config", id="F2"),
            _make_finding("test-gap", id="F3"),
        ]
        gaps = identify_gaps(findings)
        assert gaps == ["config", "rate-limit", "test-gap"]

    def test_result_is_sorted(self):
        findings = [
            _make_finding("test-gap", id="F1"),
            _make_finding("rate-limit", id="F2"),
            _make_finding("config", id="F3"),
        ]
        gaps = identify_gaps(findings)
        assert gaps == sorted(gaps)


class TestGetUnmappedCategories:
    def test_returns_expected_set(self):
        unmapped = get_unmapped_categories()
        assert set(unmapped) == {"rate-limit", "config", "test-gap"}

    def test_result_is_sorted(self):
        unmapped = get_unmapped_categories()
        assert unmapped == sorted(unmapped)


class TestReverseMapping:
    def test_all_autosweep_categories_map_back(self):
        """Every Autosweep category in the forward map should appear in the reverse map."""
        for v2_cat, as_cats in V2_TO_AUTOSWEEP.items():
            for as_cat in as_cats:
                assert as_cat in AUTOSWEEP_TO_V2
                assert AUTOSWEEP_TO_V2[as_cat] == v2_cat

    def test_reverse_map_completeness(self):
        """Reverse map should have an entry for every Autosweep category in forward map."""
        all_as_cats = set()
        for as_cats in V2_TO_AUTOSWEEP.values():
            all_as_cats.update(as_cats)
        assert set(AUTOSWEEP_TO_V2.keys()) == all_as_cats
