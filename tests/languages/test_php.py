"""Tests for languages/php.py — TDD: testy najpierw."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

from autosweep.languages.php import PHPPlugin


class TestPHPPluginDetect:
    def test_detect_composer_json(self, tmp_path: Path):
        (tmp_path / "composer.json").write_text('{"name": "vendor/app"}')
        assert PHPPlugin().detect(tmp_path)

    def test_detect_php_files(self, tmp_path: Path):
        (tmp_path / "index.php").write_text("<?php echo 'hi'; ?>")
        assert PHPPlugin().detect(tmp_path)

    def test_detect_nested_php(self, tmp_path: Path):
        src = tmp_path / "src"
        src.mkdir()
        (src / "Controller.php").write_text("<?php class Controller {}")
        assert PHPPlugin().detect(tmp_path)

    def test_detect_drupal_module(self, tmp_path: Path):
        """Directory with .module file should be detected as PHP."""
        (tmp_path / "mymodule.info.yml").write_text("name: My Module\ntype: module")
        (tmp_path / "mymodule.module").write_text("<?php function mymodule_menu() {}")
        assert PHPPlugin().detect(tmp_path)

    def test_no_php(self, tmp_path: Path):
        (tmp_path / "main.py").write_text("print('hello')")
        assert not PHPPlugin().detect(tmp_path)

    def test_name(self):
        assert PHPPlugin().name == "php"


class TestPHPPluginTools:
    def test_get_tools_includes_phpstan(self):
        tools = PHPPlugin().get_tools()
        names = [t.name for t in tools]
        assert "phpstan" in names

    def test_get_tools_includes_composer_audit(self):
        tools = PHPPlugin().get_tools()
        names = [t.name for t in tools]
        assert "composer-audit" in names

    def test_get_tools_includes_phpcs(self):
        tools = PHPPlugin().get_tools()
        names = [t.name for t in tools]
        assert "php-cs-fixer" in names


class TestPHPPluginRunTests:
    @patch("autosweep.languages.php._is_tool_available", return_value=False)
    def test_no_phpunit(self, _mock, tmp_path: Path):
        result = PHPPlugin().run_tests(tmp_path)
        assert result.passed
        assert "not found" in result.output

    @patch("autosweep.languages.php._is_tool_available", return_value=True)
    @patch("autosweep.languages.php._run")
    def test_phpunit_pass(self, mock_run, _avail, tmp_path: Path):
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="OK (5 tests, 10 assertions)\n",
            stderr="",
        )
        result = PHPPlugin().run_tests(tmp_path)
        assert result.passed
        assert result.total == 5

    @patch("autosweep.languages.php._is_tool_available", return_value=True)
    @patch("autosweep.languages.php._run")
    def test_phpunit_failure(self, mock_run, _avail, tmp_path: Path):
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="Tests: 8, Assertions: 15, Failures: 2, Errors: 1.\n",
            stderr="",
        )
        result = PHPPlugin().run_tests(tmp_path)
        assert not result.passed
        assert result.failed == 2
        assert result.errors == 1


class TestPHPPluginScanners:
    @patch("autosweep.languages.php._is_tool_available", return_value=False)
    def test_no_tools(self, _mock, tmp_path: Path):
        snapshot = PHPPlugin().run_scanners(tmp_path)
        assert snapshot.is_empty()

    @patch("autosweep.languages.php._is_tool_available", return_value=True)
    @patch("autosweep.languages.php._run")
    def test_phpstan_json_output(self, mock_run, _avail, tmp_path: Path):
        phpstan_output = json.dumps({
            "totals": {"file_errors": 3, "errors": 0},
            "files": {
                "src/Foo.php": {
                    "errors": 2,
                    "messages": [
                        {"message": "Undefined variable", "line": 10},
                        {"message": "Type mismatch", "line": 20},
                    ],
                },
                "src/Bar.php": {
                    "errors": 1,
                    "messages": [
                        {"message": "Method not found", "line": 5},
                    ],
                },
            },
        })
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout=phpstan_output,
            stderr="",
        )
        plugin = PHPPlugin()
        result = plugin._run_phpstan(tmp_path)
        assert result["phpstan_errors"] == 3

    @patch("autosweep.languages.php._is_tool_available", return_value=True)
    @patch("autosweep.languages.php._run")
    def test_composer_audit_json(self, mock_run, _avail, tmp_path: Path):
        audit_output = json.dumps({
            "advisories": {
                "vendor/package": [
                    {"advisoryId": "1", "severity": "high"},
                    {"advisoryId": "2", "severity": "medium"},
                ],
                "other/pkg": [
                    {"advisoryId": "3", "severity": "low"},
                ],
            },
        })
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout=audit_output,
            stderr="",
        )
        plugin = PHPPlugin()
        result = plugin._run_composer_audit(tmp_path)
        assert result["composer_audit_high"] == 1
        assert result["composer_audit_medium"] == 1
        assert result["composer_audit_low"] == 1


class TestPHPPluginInstall:
    @patch("autosweep.languages.php._is_tool_available", return_value=True)
    def test_skip_if_installed(self, _mock, tmp_path: Path):
        """Should not call install if tools are already available."""
        with patch("autosweep.languages.php._run") as mock_run:
            PHPPlugin().install_tools(tmp_path)
            mock_run.assert_not_called()

    @patch("autosweep.languages.php._is_tool_available", return_value=False)
    @patch("autosweep.languages.php._run")
    def test_installs_missing(self, mock_run, _avail, tmp_path: Path):
        (tmp_path / "composer.json").write_text("{}")
        PHPPlugin().install_tools(tmp_path)
        # Should have called composer require for at least phpstan
        assert mock_run.call_count > 0


class TestPHPPluginSecurity:
    """Security-related tests for PHP plugin."""

    def test_no_shell_true_in_subprocess(self):
        """Verify that _run never passes shell=True to subprocess.run."""
        import inspect

        from autosweep.languages import php
        source = inspect.getsource(php._run)
        # Remove comments/docstrings, check only actual code
        code_lines = [
            line for line in source.splitlines()
            if line.strip() and not line.strip().startswith(("#", '"""', "'''"))
        ]
        code = "\n".join(code_lines)
        assert "shell=True" not in code

    def test_detect_handles_malformed_composer(self, tmp_path: Path):
        """composer.json with invalid JSON should not crash detection."""
        (tmp_path / "composer.json").write_text("{invalid json!!!")
        # Should still detect (file exists) — detection is by file presence, not content
        assert PHPPlugin().detect(tmp_path)

    @patch("autosweep.languages.php._is_tool_available", return_value=True)
    @patch("autosweep.languages.php._run")
    def test_phpstan_malformed_json(self, mock_run, _avail, tmp_path: Path):
        """Malformed phpstan output should not crash, return empty dict."""
        mock_run.return_value = MagicMock(
            returncode=1,
            stdout="not json at all {{{{",
            stderr="",
        )
        plugin = PHPPlugin()
        result = plugin._run_phpstan(tmp_path)
        assert result == {}

    @patch("autosweep.languages.php._is_tool_available", return_value=True)
    @patch("autosweep.languages.php._run")
    def test_composer_audit_malformed_json(self, mock_run, _avail, tmp_path: Path):
        """Malformed composer audit output should not crash."""
        mock_run.return_value = MagicMock(
            returncode=0,
            stdout="broken {{{",
            stderr="",
        )
        plugin = PHPPlugin()
        result = plugin._run_composer_audit(tmp_path)
        assert result == {}
