# Getting Started

## Prerequisites

- **Python 3.10+** and pip
- **Git 2.0+** — autosweep creates branches and commits
- **LLM access** — one of:
  - `ANTHROPIC_API_KEY` environment variable (Claude API)
  - Claude Code CLI installed (subscription-based, no API key needed)
- **Language-specific tools** are installed automatically (ruff, mypy, phpstan, etc.)

For exploit testing only (optional):
- Docker
- [ddev](https://ddev.readthedocs.io/)
- Playwright (`pip install -e ".[exploit]"`)

## Installation

```bash
git clone <repo-url>
cd autosweep
pip install -e .
```

For exploit testing support:

```bash
pip install -e ".[exploit]"
playwright install chromium
```

Verify the installation:

```bash
autosweep --help
```

## Your first quality sweep

A quality sweep fixes linter errors, type issues, and warnings.

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
autosweep quality --repo /path/to/your/project --budget 10
```

What happens:

1. Autosweep detects the project language (Python or PHP)
2. Installs scanner tools if needed (ruff, mypy, bandit for Python; phpstan, composer audit for PHP)
3. Creates a branch: `autosweep/quality-2026-03-12`
4. Runs scanners to establish a baseline (e.g., `ruff_errors: 15, mypy_errors: 3`)
5. Loops up to 10 times (the `--budget`):
   - Claude analyzes the metrics and source code, picks the highest-impact issue
   - Generates a minimal fix
   - Runs tests — if tests fail, the fix is reverted
   - Runs scanners — if metrics improved with no regressions, the fix is committed
6. Generates `autosweep-report-2026-03-12.md` in the repo root

Example output:

```
Autosweep quality sweep complete.
  Accepted: 7  Rejected: 3  Total: 10
  Report: /path/to/project/autosweep-report-2026-03-12.md
```

## Your first security sweep

A security sweep has two phases:

- **Phase A** — scanner-driven fixes for known vulnerability patterns (same loop as quality, but targeting security metrics like `bandit_high`, `composer_audit_high`)
- **Phase B** — adversarial discovery where Claude acts as a penetration tester, generating exploit hypotheses across 10 attack categories (injection, XSS, auth bypass, etc.)

```bash
autosweep security --repo /path/to/your/project --budget 20 --adversarial-budget 5
```

Phase B creates regression tests in `tests/security/` for any confirmed vulnerabilities. These tests are committed so future changes don't reintroduce the vulnerability.

## Understanding the output

### Branch

All changes are committed to `autosweep/{mode}-YYYY-MM-DD`. Your main branch is never modified. Review the branch with:

```bash
git log autosweep/quality-2026-03-12 --oneline
```

### Experiment log

A JSONL file (`autosweep-experiments-*.jsonl`) records every experiment:

```json
{"type": "experiment", "experiment_id": 1, "description": "Fix unused import", "accepted": true, ...}
```

### Report

A Markdown report (`autosweep-report-*.md`) summarizes:

- Before/after metrics table
- Each experiment with result (accepted/rejected) and reason
- Timing breakdown per experiment step

### Accepted vs rejected

- **Accepted** — the fix improved at least one metric without regressing any other. Committed to the branch.
- **Rejected** — one of: tests failed, no metric improvement, metrics regressed, empty fix, or duplicate suggestion.

## LLM provider choice

### Anthropic API (default)

Requires `ANTHROPIC_API_KEY`. Uses the Anthropic SDK directly.

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
autosweep quality --repo . --model sonnet
```

Available models: `sonnet` (default, faster/cheaper), `opus` (more capable).

### Claude Code CLI

If you have Claude Code installed, autosweep can use it as the LLM backend via `ClaudeCodeProvider`. This uses your Claude Code subscription — no API key needed. The provider invokes `claude -p` as a subprocess.

This is primarily used through the Claude Code skill integration (see below).

## Claude Code skill

Autosweep includes a Claude Code skill. In Claude Code, type:

```
/autosweep
```

The skill will:

1. Check if autosweep is installed (install from local source if not)
2. Detect languages in the current repository
3. Ask which mode to run (quality / security / sweep)
4. Run autosweep and present the report

Install the skill by symlinking:

```bash
ln -s /path/to/autosweep/src/autosweep/skill/SKILL.md .claude/skills/autosweep/SKILL.md
```

## Common issues

**"ANTHROPIC_API_KEY not set"** — Export the key: `export ANTHROPIC_API_KEY="sk-ant-..."`

**"No language plugins detected"** — Autosweep needs a Python project (with `pyproject.toml`, `setup.py`, or `*.py` files) or a PHP project (with `composer.json` or `*.php` files).

**"Git repository required"** — Run autosweep inside a git repository. Initialize one with `git init && git add -A && git commit -m "initial"`.

**Tests always fail** — Autosweep requires a passing test suite as baseline. Fix failing tests before running a sweep.

**Scanner not found** — Autosweep attempts to install tools automatically. If it fails, install manually (e.g., `pip install ruff mypy bandit` for Python).

**Rate limiting** — The Claude API provider retries automatically (3 attempts with exponential backoff). If you hit persistent rate limits, reduce the budget or switch to `--model sonnet`.
