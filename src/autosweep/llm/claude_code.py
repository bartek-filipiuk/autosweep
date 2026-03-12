"""Claude Code CLI provider — uses local Claude Code subscription, no API key needed."""

from __future__ import annotations

import json
import logging
import os
import subprocess

from autosweep.core.metrics import MetricSnapshot
from autosweep.llm.base import Fix, LLMError, LLMProvider, Suggestion

log = logging.getLogger(__name__)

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

EXPLOIT_SYSTEM_PROMPT = """\
You are a security researcher. Analyze source code for vulnerabilities.
For each attack category, generate a hypothesis about a specific vulnerability
in the provided code. If you find a potential vulnerability, describe it and
provide a test that would confirm it.

Respond with JSON:
{"category": "...", "description": "...", "exploit_test": "...", "file": "..."}
Or respond with: null
"""


class ClaudeCodeProvider(LLMProvider):
    """LLM provider that uses the local Claude Code CLI (subscription-based, no API key)."""

    def __init__(self, model: str = "sonnet", effort: str = "high") -> None:
        self.model = model
        self.effort = effort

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

        response = self._call(SYSTEM_PROMPT, user_msg)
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

        response = self._call(SYSTEM_PROMPT, user_msg)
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
        response = self._call(EXPLOIT_SYSTEM_PROMPT, user_msg)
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

    def refine_with_search(self, hypothesis: dict[str, str]) -> dict[str, str]:
        """Refine a hypothesis using web search to find framework-specific fix.

        Takes an existing hypothesis and enriches it with concrete fix
        recommendations found via web search.
        """
        desc = hypothesis.get("description", "")
        file = hypothesis.get("file", "")
        category = hypothesis.get("category", "")

        # Detect framework from file extension
        framework = "PHP"
        if file.endswith((".module", ".install", ".theme", ".inc")):
            framework = "Drupal"

        prompt = (
            f"I found a {category} vulnerability in a {framework} project:\n\n"
            f"File: {file}\n"
            f"Description: {desc}\n\n"
            f"Search the web for the recommended {framework} API functions "
            f"to fix this type of vulnerability. Then respond with JSON:\n"
            f'{{"fix_functions": ["function1()", "function2()"], '
            f'"fix_description": "how to apply the fix", '
            f'"original_description": "<keep the original description and append fix info>"}}'
        )

        try:
            response = self._call_with_tools(
                EXPLOIT_SYSTEM_PROMPT, prompt, ["WebSearch", "WebFetch"],
            )
        except LLMError:
            log.warning("Web search refinement failed, keeping original hypothesis")
            return hypothesis

        data = self._parse_json(response)
        if not data:
            return hypothesis

        # Merge: enrich the original hypothesis with fix info
        refined = dict(hypothesis)
        fix_desc = data.get("fix_description", "")
        fix_funcs = data.get("fix_functions", [])
        if fix_funcs:
            funcs_str = ", ".join(str(f) for f in fix_funcs)
            refined["description"] = (
                f"{desc} Fix: use {funcs_str}. {fix_desc}"
            )
            refined["fix_functions"] = funcs_str
        return refined

    def _call(self, system_prompt: str, user_message: str) -> str:
        """Call Claude Code CLI with the given prompt."""
        return self._call_with_tools(system_prompt, user_message, tools=None)

    def _call_with_tools(
        self, system_prompt: str, user_message: str,
        tools: list[str] | None = None,
    ) -> str:
        """Call Claude Code CLI, optionally with specific tools enabled."""
        prompt = f"{system_prompt}\n\n---\n\n{user_message}"

        env = os.environ.copy()
        env.pop("CLAUDECODE", None)  # allow nested invocation

        cmd = [
            "claude", "-p", prompt,
            "--output-format", "json",
            "--model", self.model,
            "--effort", self.effort,
        ]
        if tools:
            cmd.extend(["--allowedTools", " ".join(tools)])

        timeout = 180 if tools else 120  # more time when web searching

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
        except FileNotFoundError as e:
            raise LLMError("claude CLI not found — install Claude Code") from e
        except subprocess.TimeoutExpired as e:
            raise LLMError(f"claude CLI timed out after {timeout}s") from e

        if result.returncode != 0:
            stderr = result.stderr[:500] if result.stderr else ""
            raise LLMError(f"claude CLI failed (exit {result.returncode}): {stderr}")

        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as e:
            raise LLMError(f"Failed to parse claude CLI output: {e}") from e

        if data.get("is_error"):
            raise LLMError(f"claude CLI error: {data.get('result', 'unknown')}")

        return data.get("result", "")

    @staticmethod
    def _parse_json(text: str) -> dict[str, str | int]:
        """Extract JSON from LLM response."""
        text = text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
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
