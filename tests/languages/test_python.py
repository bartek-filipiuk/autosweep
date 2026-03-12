"""Tests for languages/python.py."""

from pathlib import Path
from unittest.mock import patch

from autosweep.languages.python import PythonPlugin


class TestPythonPluginDetect:
    def test_detect_pyproject(self, tmp_path: Path):
        (tmp_path / "pyproject.toml").write_text("[project]")
        assert PythonPlugin().detect(tmp_path)

    def test_detect_setup_py(self, tmp_path: Path):
        (tmp_path / "setup.py").write_text("")
        assert PythonPlugin().detect(tmp_path)

    def test_detect_requirements(self, tmp_path: Path):
        (tmp_path / "requirements.txt").write_text("")
        assert PythonPlugin().detect(tmp_path)

    def test_detect_py_files(self, tmp_path: Path):
        (tmp_path / "app.py").write_text("x = 1")
        assert PythonPlugin().detect(tmp_path)

    def test_no_python(self, tmp_path: Path):
        (tmp_path / "index.js").write_text("")
        assert not PythonPlugin().detect(tmp_path)


class TestPythonPluginTools:
    def test_get_tools(self):
        tools = PythonPlugin().get_tools()
        names = [t.name for t in tools]
        assert "ruff" in names
        assert "mypy" in names
        assert "bandit" in names


class TestPythonPluginRunTests:
    @patch("autosweep.languages.python._is_tool_available", return_value=False)
    def test_pytest_not_found(self, _mock, tmp_path: Path):
        result = PythonPlugin().run_tests(tmp_path)
        assert result.passed
        assert "not found" in result.output


class TestPythonPluginScanners:
    @patch("autosweep.languages.python._is_tool_available", return_value=False)
    def test_no_tools_available(self, _mock, tmp_path: Path):
        snapshot = PythonPlugin().run_scanners(tmp_path)
        assert snapshot.is_empty()
