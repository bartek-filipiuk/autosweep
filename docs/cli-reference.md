# CLI Reference

## Commands

### `autosweep quality`

Run a quality sweep — fix linter errors, type issues, and warnings.

```
autosweep quality [OPTIONS]
```

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--repo` | PATH | `.` | Path to git repository |
| `--budget` | INT | `50` | Maximum number of experiments |
| `--lang` | TEXT | `auto` | Language override (`python`, `php`, `auto`) |
| `--verbose` | FLAG | off | Show detailed experiment logs |
| `--model` | CHOICE | `sonnet` | LLM model (`opus`, `sonnet`) |

Creates branch `autosweep/quality-YYYY-MM-DD`. Commits use `fix:` prefix.

### `autosweep security`

Run a security sweep — Phase A (known patterns via scanners) + Phase B (adversarial discovery via LLM pentester).

```
autosweep security [OPTIONS]
```

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--repo` | PATH | `.` | Path to git repository |
| `--budget` | INT | `30` | Max experiments for known patterns (Phase A) |
| `--adversarial-budget` | INT | `5` | Max adversarial hypotheses (Phase B) |
| `--verbose` | FLAG | off | Show detailed logs |
| `--model` | CHOICE | `sonnet` | LLM model (`opus`, `sonnet`) |

Creates branch `autosweep/security-YYYY-MM-DD`. Commits use `security:` prefix. Adversarial regression tests are saved to `tests/security/`.

### `autosweep sweep`

Run quality + security sweeps combined.

```
autosweep sweep [OPTIONS]
```

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--repo` | PATH | `.` | Path to git repository |
| `--budget` | INT | `50` | Total experiment budget |
| `--verbose` | FLAG | off | Show detailed logs |
| `--model` | CHOICE | `sonnet` | LLM model (`opus`, `sonnet`) |

Budget split: 60% quality, 40% security.

## Global behavior

All commands:

- Detect the project language automatically (Python or PHP)
- Install scanner tools if not present
- Create a dedicated branch (never modify main/master)
- Generate a Markdown report in the repo root
- Log experiments to a JSONL file

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | Improvements were made (at least one experiment accepted) |
| `1` | No changes — nothing to improve or all experiments rejected |
| `2` | Error — missing API key, not a git repo, scanner failure, etc. |

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes (for API provider) | Anthropic API key for Claude |

Not required when using `ClaudeCodeProvider` (Claude Code CLI subscription).

## Model selection

| Flag value | Model ID | Notes |
|------------|----------|-------|
| `sonnet` | `claude-sonnet-4-20250514` | Default. Faster, cheaper. |
| `opus` | `claude-opus-4-20250514` | More capable for complex fixes. |

## LLM provider selection

The CLI uses `ClaudeAPIProvider` by default (requires `ANTHROPIC_API_KEY`).

`ClaudeCodeProvider` is available for programmatic use and the Claude Code skill. It invokes `claude -p` as a subprocess, using the local Claude Code subscription with no API key required.

## Output artifacts

| Artifact | Path | Description |
|----------|------|-------------|
| Branch | `autosweep/{mode}-YYYY-MM-DD` | All accepted commits |
| Markdown report | `autosweep-report-YYYY-MM-DD.md` | Summary with metrics, experiments, timing |
| Experiment log | `autosweep-experiments-*.jsonl` | Machine-readable record of every experiment |
| Debug log | `autosweep-YYYY-MM-DD.log` | Full debug log (with `--verbose`) |
| HTML report | `exploit-report-*.html` | Exploit test results (security mode with exploit testing) |

## Logging

- Console: `INFO` level by default, `DEBUG` with `--verbose`
- File: always `DEBUG` level, written to `autosweep-YYYY-MM-DD.log` in the repo root
- Format: `%(levelname)s: %(message)s` (console), full timestamp (file)

## Claude Code skill

Autosweep is available as a Claude Code skill. Type `/autosweep` in Claude Code to run interactively.

The skill will:

1. Check if autosweep is installed (install from local source if not)
2. Detect languages in the current repo
3. Ask which mode to run (quality / security / sweep)
4. Run autosweep and present the report

Install the skill:

```bash
ln -s /path/to/autosweep/src/autosweep/skill/SKILL.md .claude/skills/autosweep/SKILL.md
```
