"""Tests for languages/detector.py."""

from pathlib import Path

from autosweep.languages.detector import detect_languages


class TestDetectLanguages:
    def test_python_project(self, tmp_path: Path):
        (tmp_path / "pyproject.toml").write_text("[project]\nname='test'")
        plugins = detect_languages(tmp_path)
        assert len(plugins) == 1
        assert plugins[0].name == "python"

    def test_requirements_txt(self, tmp_path: Path):
        (tmp_path / "requirements.txt").write_text("click\n")
        plugins = detect_languages(tmp_path)
        assert len(plugins) == 1
        assert plugins[0].name == "python"

    def test_py_files(self, tmp_path: Path):
        (tmp_path / "main.py").write_text("print('hello')")
        plugins = detect_languages(tmp_path)
        assert len(plugins) == 1

    def test_empty_dir(self, tmp_path: Path):
        plugins = detect_languages(tmp_path)
        assert len(plugins) == 0

    def test_no_supported_language(self, tmp_path: Path):
        (tmp_path / "main.rb").write_text("puts 'hello'")
        plugins = detect_languages(tmp_path)
        assert len(plugins) == 0
