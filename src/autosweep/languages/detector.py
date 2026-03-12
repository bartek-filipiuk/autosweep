"""Auto-detection of languages in a repository."""

from __future__ import annotations

from pathlib import Path

from autosweep.languages.base import LanguagePlugin
from autosweep.languages.php import PHPPlugin
from autosweep.languages.python import PythonPlugin


def get_all_plugins() -> list[LanguagePlugin]:
    """Return all available language plugins."""
    return [PythonPlugin(), PHPPlugin()]


def detect_languages(path: Path) -> list[LanguagePlugin]:
    """Detect which languages are present in the given repo."""
    detected = []
    for plugin in get_all_plugins():
        if plugin.detect(path):
            detected.append(plugin)
    return detected
