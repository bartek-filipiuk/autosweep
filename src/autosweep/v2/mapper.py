"""Map V2 categories to Autosweep attack categories."""

from __future__ import annotations

from autosweep.v2.parser import V2Finding

# V2 category -> list of Autosweep ATTACK_CATEGORIES keys
V2_TO_AUTOSWEEP: dict[str, list[str]] = {
    "auth": ["auth_bypass"],
    "injection": ["injection", "xss", "ssrf", "deserialization", "mass_assignment"],
    "rate-limit": ["rate_limiting"],
    "exposure": ["info_leak"],
    "config": ["security_headers"],
    "upload": ["path_traversal"],
    "dependency": [],  # handled by search/cve.py
    "crypto": ["crypto"],
    "concurrency": ["race_condition"],
    "test-gap": [],  # meta-category, no direct mapping
}

# Reverse: Autosweep category -> V2 category
AUTOSWEEP_TO_V2: dict[str, str] = {}
for _v2_cat, _as_cats in V2_TO_AUTOSWEEP.items():
    for _as_cat in _as_cats:
        AUTOSWEEP_TO_V2[_as_cat] = _v2_cat


# Categories that exist in V2 but have no Autosweep checker module yet
_CATEGORIES_WITHOUT_CHECKER = {"rate-limit", "config", "test-gap"}


def map_v2_finding(finding: V2Finding) -> list[str]:
    """Map a V2 finding to Autosweep attack category keys.

    Returns list of matching Autosweep ATTACK_CATEGORIES keys.
    Empty list if no direct mapping exists.
    """
    return list(V2_TO_AUTOSWEEP.get(finding.category, []))


def identify_gaps(findings: list[V2Finding]) -> list[str]:
    """Identify V2 categories present in findings that lack Autosweep coverage.

    Returns list of V2 category strings that need new checker modules.
    """
    finding_categories = {f.category for f in findings}
    return sorted(finding_categories & _CATEGORIES_WITHOUT_CHECKER)


def get_unmapped_categories() -> list[str]:
    """Return V2 categories that have no Autosweep equivalent."""
    return sorted(_CATEGORIES_WITHOUT_CHECKER)
