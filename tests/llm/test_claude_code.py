"""Tests for llm/claude_code.py — Claude Code CLI provider."""

import json
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from autosweep.core.metrics import MetricSnapshot
from autosweep.llm.base import LLMError
from autosweep.llm.claude_code import ClaudeCodeProvider


def _cli_result(text: str, returncode: int = 0) -> MagicMock:
    """Create a mock subprocess result mimicking claude CLI JSON output."""
    output = json.dumps({
        "type": "result",
        "is_error": False,
        "result": text,
    })
    return MagicMock(returncode=returncode, stdout=output, stderr="")


def _cli_error(msg: str) -> MagicMock:
    return MagicMock(
        returncode=1, stdout="", stderr=msg,
    )


class TestClaudeCodeCall:
    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_call_returns_result(self, mock_run):
        mock_run.return_value = _cli_result("hello world")
        provider = ClaudeCodeProvider()
        result = provider._call("system", "user msg")
        assert result == "hello world"

    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_call_unsets_claudecode_env(self, mock_run):
        mock_run.return_value = _cli_result("ok")
        provider = ClaudeCodeProvider()
        provider._call("sys", "msg")
        env = mock_run.call_args[1]["env"]
        assert "CLAUDECODE" not in env

    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_call_passes_model(self, mock_run):
        mock_run.return_value = _cli_result("ok")
        provider = ClaudeCodeProvider(model="haiku")
        provider._call("sys", "msg")
        args = mock_run.call_args[0][0]
        assert "--model" in args
        idx = args.index("--model")
        assert args[idx + 1] == "haiku"

    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_call_raises_on_cli_not_found(self, mock_run):
        mock_run.side_effect = FileNotFoundError()
        provider = ClaudeCodeProvider()
        with pytest.raises(LLMError, match="not found"):
            provider._call("sys", "msg")

    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_call_raises_on_timeout(self, mock_run):
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="claude", timeout=120)
        provider = ClaudeCodeProvider()
        with pytest.raises(LLMError, match="timed out"):
            provider._call("sys", "msg")

    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_call_raises_on_nonzero_exit(self, mock_run):
        mock_run.return_value = _cli_error("bad things")
        provider = ClaudeCodeProvider()
        with pytest.raises(LLMError, match="failed"):
            provider._call("sys", "msg")

    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_call_raises_on_is_error(self, mock_run):
        output = json.dumps({"type": "result", "is_error": True, "result": "boom"})
        mock_run.return_value = MagicMock(returncode=0, stdout=output, stderr="")
        provider = ClaudeCodeProvider()
        with pytest.raises(LLMError, match="boom"):
            provider._call("sys", "msg")


class TestClaudeCodeAnalyze:
    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_analyze_issues(self, mock_run):
        response = json.dumps({
            "file": "foo.module", "issue": "XSS via #markup",
            "reasoning": "unsanitized", "priority": 1,
        })
        mock_run.return_value = _cli_result(response)
        provider = ClaudeCodeProvider()
        suggestion = provider.analyze_issues(
            {"foo.module": "<?php code"},
            MetricSnapshot({"errors": 3}),
            [],
        )
        assert suggestion.file == "foo.module"
        assert "XSS" in suggestion.issue


class TestClaudeCodeExploit:
    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_exploit_hypothesis_returns_dict(self, mock_run):
        response = json.dumps({
            "category": "xss",
            "description": "Stored XSS in markup",
            "exploit_test": "def test(): ...",
            "file": "mymodule.module",
        })
        mock_run.return_value = _cli_result(response)
        provider = ClaudeCodeProvider()
        result = provider.generate_exploit_hypothesis(
            {"mymodule.module": "<?php"},
            "xss", "Cross-site scripting", [],
        )
        assert result is not None
        assert result["category"] == "xss"

    @patch("autosweep.llm.claude_code.subprocess.run")
    def test_exploit_hypothesis_returns_none_on_null(self, mock_run):
        mock_run.return_value = _cli_result("null")
        provider = ClaudeCodeProvider()
        result = provider.generate_exploit_hypothesis(
            {"foo.php": "<?php"}, "injection", "SQL injection", [],
        )
        assert result is None
