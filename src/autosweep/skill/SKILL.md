---
name: autosweep
description: Use when the user wants to run an autonomous code quality or security sweep on a repository. Triggers on "autosweep", "quality sweep", "security sweep", "sweep the code", "fix linter issues automatically", "find security vulnerabilities", or "run autosweep".
---

You are running **autosweep** — an autonomous code quality and security improvement tool.

## Step 1: Check installation

Run this command to verify autosweep is installed:

```bash
python -c "from autosweep.cli import main; print('autosweep OK')" 2>&1
```

If it fails, install from the local source (NEVER from the internet):

```bash
pip install -e /path/to/autosweep
```

Where `/path/to/autosweep` is the directory containing `pyproject.toml`. Look for it relative to the current repo — try `../autosweep`, `./autosweep`, or ask the user.

## Step 2: Validate environment

Check that `ANTHROPIC_API_KEY` is set:

```bash
python -c "import os; assert os.environ.get('ANTHROPIC_API_KEY'), 'ANTHROPIC_API_KEY not set'"
```

If not set, ask the user to provide it.

## Step 3: Detect languages and confirm

Run language detection on the current repo:

```python
from autosweep.languages.detector import detect_languages
from pathlib import Path

plugins = detect_languages(Path("."))
print("Detected:", [p.name for p in plugins])
```

Tell the user what was detected and ask which mode to run:

- **quality** — fix linter/type issues (default)
- **security** — find and fix vulnerabilities + adversarial testing
- **sweep** — both (60% quality, 40% security)

## Step 4: Confirm parameters

Before running, confirm with the user:

| Parameter | Default | Notes |
|-----------|---------|-------|
| `--repo` | `.` | Current directory. **NEVER use `/` or paths outside the project.** |
| `--budget` | 50 (quality), 30 (security) | Number of experiments |
| `--model` | `sonnet` | `opus` for harder problems |
| `--verbose` | off | Show experiment details |

## Step 5: Run autosweep

Execute via Bash. Example:

```bash
python -c "from autosweep.cli import main; main()" quality --repo . --budget 50 --verbose
```

Or if installed as CLI entry point:

```bash
autosweep quality --repo . --budget 50 --verbose
```

**IMPORTANT**: Run with `--verbose` so you can show progress to the user.

## Step 6: Present results

After the sweep completes:

1. Read the generated report file (`autosweep-report-*.md` in the repo root)
2. Present a summary to the user:
   - How many improvements were made
   - Which files were changed
   - Branch name (e.g. `autosweep/quality-2026-03-10`)
   - Key metrics before/after
3. If security mode: show findings table and any new regression tests

## Security rules

- **NEVER** run with `--repo /` or `--repo ~` or any path outside the project
- **NEVER** push changes without explicit user confirmation
- **NEVER** install autosweep from PyPI or any remote source — only `pip install -e` from local path
- **NEVER** hardcode or log API keys
- If the tool creates a branch, inform the user but do NOT push it
