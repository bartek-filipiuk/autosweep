"""Tests for checkers/registry.py."""

from __future__ import annotations

from autosweep.checkers.headers import SecurityHeadersChecker
from autosweep.checkers.rate_limiting import RateLimitingChecker
from autosweep.checkers.registry import (
    get_all_checkers,
    get_checker_by_name,
    get_checkers_for_category,
)


def test_get_all_checkers_returns_expected():
    checkers = get_all_checkers()
    assert len(checkers) == 2
    names = {c.name for c in checkers}
    assert names == {"security_headers", "rate_limiting"}


def test_get_all_checkers_types():
    checkers = get_all_checkers()
    types = {type(c) for c in checkers}
    assert SecurityHeadersChecker in types
    assert RateLimitingChecker in types


def test_get_checker_by_name_valid():
    checker = get_checker_by_name("security_headers")
    assert checker is not None
    assert checker.name == "security_headers"
    assert isinstance(checker, SecurityHeadersChecker)


def test_get_checker_by_name_rate_limiting():
    checker = get_checker_by_name("rate_limiting")
    assert checker is not None
    assert checker.name == "rate_limiting"
    assert isinstance(checker, RateLimitingChecker)


def test_get_checker_by_name_invalid():
    checker = get_checker_by_name("nonexistent_checker")
    assert checker is None


def test_get_checker_by_name_empty_string():
    checker = get_checker_by_name("")
    assert checker is None


def test_get_checkers_for_category_config():
    checkers = get_checkers_for_category("config")
    assert len(checkers) >= 1
    names = {c.name for c in checkers}
    assert "security_headers" in names


def test_get_checkers_for_category_rate_limit():
    checkers = get_checkers_for_category("rate-limit")
    assert len(checkers) >= 1
    names = {c.name for c in checkers}
    assert "rate_limiting" in names


def test_get_checkers_for_category_nonexistent():
    checkers = get_checkers_for_category("nonexistent_category")
    assert len(checkers) == 0
