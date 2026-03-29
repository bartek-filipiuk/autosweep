"""Anthropic Claude API implementation of LLMProvider."""

from __future__ import annotations

import json
import logging
import os
import time

import anthropic

from autosweep.core.metrics import MetricSnapshot
from autosweep.llm.base import Fix, LLMError, LLMProvider, Suggestion

log = logging.getLogger(__name__)

EXPLOIT_SYSTEM_PROMPT = """\
You are a security researcher. Analyze source code for vulnerabilities.
For each attack category, generate a hypothesis about a specific vulnerability
in the provided code. If you find a potential vulnerability, describe it and
provide a test that would confirm it.

Respond with JSON:
{"category": "...", "description": "...", "exploit_test": "...", "file": "..."}
Or respond with: null
"""

REPORT_EXTRACTION_PROMPT = """\
You are a structured data extractor. Parse the following security audit report \
and extract ALL findings and metadata into JSON.
Return ONLY valid JSON with this structure:
{
  "stack": "...",
  "attack_surface": "...",
  "test_quality": "STRONG|ADEQUATE|WEAK|UNRELIABLE",
  "score": 0,
  "findings": [...],
  "doc_vs_reality": [...],
  "recommendations": [...],
  "non_issues": [...]
}
"""

SYSTEM_PROMPT = """\
You are a code quality expert. You analyze code and metrics to suggest and implement fixes.
You focus on reducing linter errors, type errors, and security issues.
You never break existing tests. You make minimal, focused changes.

When analyzing issues, respond with JSON:
{"file": "path/to/file.py", "issue": "description", "reasoning": "why this first", "priority": 1}

When generating fixes, respond with JSON:
{"file": "path/to/file.py", "original": "exact code to replace",
 "replacement": "new code", "reasoning": "why this fix"}
"""


class ClaudeAPIProvider(LLMProvider):
    def __init__(self, model: str = "claude-sonnet-4-20250514") -> None:
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY environment variable not set")
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def analyze_issues(
        self,
        files: dict[str, str],
        metrics: MetricSnapshot,
        history: list[str],
    ) -> Suggestion:
        files_summary = "\n".join(
            f"--- {path} ---\n{content[:2000]}" for path, content in files.items()
        )
        metrics_str = "\n".join(f"  {k}: {v}" for k, v in metrics.values.items())
        history_str = "\n".join(f"  - {h}" for h in history[-10:]) if history else "  (none)"

        user_msg = (
            f"Analyze these files and metrics. Suggest which issue to fix next.\n\n"
            f"Current metrics:\n{metrics_str}\n\n"
            f"Recent history:\n{history_str}\n\n"
            f"Files:\n{files_summary}\n\n"
            f"Respond with a single JSON object."
        )

        response = self._call(user_msg)
        data = self._parse_json(response)
        return Suggestion(
            file=data.get("file", ""),
            issue=data.get("issue", ""),
            reasoning=data.get("reasoning", ""),
            priority=data.get("priority", 0),
        )

    def generate_fix(
        self,
        file_path: str,
        file_content: str,
        issue: str,
        context: str,
    ) -> Fix:
        user_msg = (
            f"Fix this issue in {file_path}:\n\n"
            f"Issue: {issue}\n\n"
            f"Context: {context}\n\n"
            f"File content:\n{file_content}\n\n"
            f"Respond with a single JSON object with exact code replacement."
        )

        response = self._call(user_msg)
        data = self._parse_json(response)
        return Fix(
            file=data.get("file", file_path),
            original=data.get("original", ""),
            replacement=data.get("replacement", ""),
            reasoning=data.get("reasoning", ""),
        )

    def generate_exploit_hypothesis(
        self,
        files: dict[str, str],
        category: str,
        category_description: str,
        past_hypotheses: list[str],
    ) -> dict[str, str] | None:
        files_summary = "\n".join(
            f"--- {path} ---\n{content[:3000]}" for path, content in files.items()
        )
        past = "\n".join(f"- {h}" for h in past_hypotheses) if past_hypotheses else "(none)"
        user_msg = (
            f"Category: {category} — {category_description}\n\n"
            f"Past hypotheses (avoid repeating):\n{past}\n\n"
            f"Source files:\n{files_summary}\n\n"
            f"Analyze for {category} vulnerabilities. Respond with JSON or null."
        )
        response = self._call_with_system(EXPLOIT_SYSTEM_PROMPT, user_msg)
        if "null" in response.lower() and "{" not in response:
            return None
        data = self._parse_json(response)
        if not data or not data.get("description"):
            return None
        return {
            "category": str(data.get("category", category)),
            "description": str(data.get("description", "")),
            "exploit_test": str(data.get("exploit_test", "")),
            "file": str(data.get("file", "")),
        }

    def parse_security_report(self, report_content: str) -> dict:
        """Parse a security audit report into structured JSON data."""
        user_msg = (
            f"Parse this security audit report:\n\n{report_content}\n\n"
            f"Return ONLY valid JSON."
        )
        response = self._call_with_system(REPORT_EXTRACTION_PROMPT, user_msg)
        data = self._parse_json(response)
        return data

    MAX_RETRIES = 3
    RETRY_DELAYS = [1.0, 2.0, 4.0]

    def _call(self, user_message: str) -> str:
        """Make an API call to Claude with retry on transient errors."""
        return self._call_with_system(SYSTEM_PROMPT, user_message)

    def _call_with_system(self, system_prompt: str, user_message: str) -> str:
        """Make an API call to Claude with a custom system prompt."""
        for attempt in range(self.MAX_RETRIES + 1):
            try:
                message = self.client.messages.create(
                    model=self.model,
                    max_tokens=4096,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_message}],
                )
                return message.content[0].text
            except anthropic.AuthenticationError as e:
                raise LLMError("Invalid API key") from e
            except (
                anthropic.RateLimitError,
                anthropic.APIConnectionError,
                anthropic.APITimeoutError,
            ) as e:
                if attempt == self.MAX_RETRIES:
                    raise LLMError(
                        f"API failed after {self.MAX_RETRIES} retries: {e}"
                    ) from e
                delay = self.RETRY_DELAYS[attempt]
                log.warning(
                    "API error (attempt %d/%d), retrying in %.1fs: %s",
                    attempt + 1, self.MAX_RETRIES, delay, e,
                )
                time.sleep(delay)

    @staticmethod
    def _parse_json(text: str) -> dict[str, str | int]:
        """Extract JSON from LLM response."""
        # Try to find JSON in the response
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            # Remove first and last ``` lines
            json_lines = []
            inside = False
            for line in lines:
                if line.startswith("```") and not inside:
                    inside = True
                    continue
                if line.startswith("```") and inside:
                    break
                if inside:
                    json_lines.append(line)
            text = "\n".join(json_lines)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            log.warning("Failed to parse LLM JSON response: %s", text[:200])
            return {}
