"""Tests for llm/claude_api.py — retry logic and exploit hypothesis."""

import json
from unittest.mock import MagicMock, patch

import anthropic
import pytest

from autosweep.llm.base import LLMError
from autosweep.llm.claude_api import ClaudeAPIProvider


@pytest.fixture
def provider():
    """Create a ClaudeAPIProvider with mocked client."""
    with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-key"}):
        p = ClaudeAPIProvider()
    p.client = MagicMock()
    return p


def _mock_success(text: str = "ok") -> MagicMock:
    msg = MagicMock()
    msg.content = [MagicMock(text=text)]
    return msg


class TestCallRetry:
    def test_call_retries_on_rate_limit(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.side_effect = [
            anthropic.RateLimitError(
                message="rate limited",
                response=MagicMock(status_code=429),
                body=None,
            ),
            anthropic.RateLimitError(
                message="rate limited",
                response=MagicMock(status_code=429),
                body=None,
            ),
            _mock_success("success"),
        ]

        with patch("autosweep.llm.claude_api.time.sleep"):
            result = provider._call("test")

        assert result == "success"
        assert provider.client.messages.create.call_count == 3

    def test_call_retries_on_connection_error(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.side_effect = [
            anthropic.APIConnectionError(request=MagicMock()),
            _mock_success("recovered"),
        ]

        with patch("autosweep.llm.claude_api.time.sleep"):
            result = provider._call("test")

        assert result == "recovered"
        assert provider.client.messages.create.call_count == 2

    def test_call_gives_up_after_max_retries(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.side_effect = anthropic.RateLimitError(
            message="rate limited",
            response=MagicMock(status_code=429),
            body=None,
        )

        with patch("autosweep.llm.claude_api.time.sleep"), pytest.raises(LLMError, match="retries"):
            provider._call("test")

        assert provider.client.messages.create.call_count == 4  # 1 + 3 retries

    def test_call_no_retry_on_auth_error(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.side_effect = anthropic.AuthenticationError(
            message="bad key",
            response=MagicMock(status_code=401),
            body=None,
        )

        with pytest.raises(LLMError, match="Invalid API key"):
            provider._call("test")

        assert provider.client.messages.create.call_count == 1

    def test_call_exponential_backoff_delays(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.side_effect = [
            anthropic.RateLimitError(
                message="rate limited",
                response=MagicMock(status_code=429),
                body=None,
            ),
            anthropic.RateLimitError(
                message="rate limited",
                response=MagicMock(status_code=429),
                body=None,
            ),
            anthropic.RateLimitError(
                message="rate limited",
                response=MagicMock(status_code=429),
                body=None,
            ),
            _mock_success("ok"),
        ]

        with patch("autosweep.llm.claude_api.time.sleep") as mock_sleep:
            result = provider._call("test")

        assert result == "ok"
        delays = [call.args[0] for call in mock_sleep.call_args_list]
        assert delays == [1.0, 2.0, 4.0]


class TestExploitHypothesis:
    def test_returns_dict_on_valid_json(self, provider: ClaudeAPIProvider):
        response_json = json.dumps({
            "category": "xss",
            "description": "Unescaped user input in #markup",
            "exploit_test": "def test_xss(): ...",
            "file": "mymodule.module",
        })
        provider.client.messages.create.return_value = _mock_success(response_json)

        result = provider.generate_exploit_hypothesis(
            files={"mymodule.module": "<?php function foo() {}"},
            category="xss",
            category_description="Cross-site scripting",
            past_hypotheses=[],
        )

        assert result is not None
        assert result["category"] == "xss"
        assert result["description"] == "Unescaped user input in #markup"
        assert result["file"] == "mymodule.module"

    def test_returns_none_on_null_response(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.return_value = _mock_success("null")

        result = provider.generate_exploit_hypothesis(
            files={"foo.php": "<?php"},
            category="injection",
            category_description="SQL injection",
            past_hypotheses=[],
        )

        assert result is None

    def test_returns_none_on_empty_description(self, provider: ClaudeAPIProvider):
        response_json = json.dumps({"category": "xss", "description": ""})
        provider.client.messages.create.return_value = _mock_success(response_json)

        result = provider.generate_exploit_hypothesis(
            files={"foo.php": "<?php"},
            category="xss",
            category_description="XSS",
            past_hypotheses=[],
        )

        assert result is None

    def test_calls_api_with_category(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.return_value = _mock_success("null")

        provider.generate_exploit_hypothesis(
            files={"test.module": "<?php hook_menu()"},
            category="auth_bypass",
            category_description="Authentication bypass",
            past_hypotheses=["previous finding"],
        )

        call_args = provider.client.messages.create.call_args
        user_msg = call_args[1]["messages"][0]["content"]
        assert "auth_bypass" in user_msg
        assert "Authentication bypass" in user_msg
        assert "previous finding" in user_msg

    def test_uses_exploit_system_prompt(self, provider: ClaudeAPIProvider):
        provider.client.messages.create.return_value = _mock_success("null")

        provider.generate_exploit_hypothesis(
            files={"foo.php": "<?php"},
            category="xss",
            category_description="XSS",
            past_hypotheses=[],
        )

        call_args = provider.client.messages.create.call_args
        system = call_args[1]["system"]
        assert "security researcher" in system.lower()
