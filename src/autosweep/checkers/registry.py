"""Checker registry — discover and access security checker modules."""

from __future__ import annotations

from autosweep.checkers.base import SecurityChecker
from autosweep.checkers.headers import SecurityHeadersChecker
from autosweep.checkers.rate_limiting import RateLimitingChecker


def get_all_checkers() -> list[SecurityChecker]:
    """Return all available security checker instances."""
    return [
        SecurityHeadersChecker(),
        RateLimitingChecker(),
    ]


def get_checker_by_name(name: str) -> SecurityChecker | None:
    """Return a specific checker by name, or None if not found."""
    for checker in get_all_checkers():
        if checker.name == name:
            return checker
    return None


def get_checkers_for_category(category: str) -> list[SecurityChecker]:
    """Return all checkers that cover a given V2 category."""
    return [c for c in get_all_checkers() if category in c.categories]
