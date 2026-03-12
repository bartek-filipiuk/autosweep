# Autosweep

Autonomous code quality and security improvement tool using LLMs — inspired by [Karpathy's autoresearch](https://github.com/karpathy/autoresearch).

## What is this?

Autosweep runs an autonomous loop that iteratively improves your codebase. It analyzes scanner output with Claude, generates targeted fixes, runs tests to verify safety, and keeps only changes that improve metrics with zero regressions. All changes happen on a separate branch — your main branch is never touched.

```
  ┌─────────────────────────────────────────────────────┐
  │                  AUTORESEARCH LOOP                   │
  │                                                      │
  │   Baseline ─► Analyze ─► Fix ─► Test ─► Measure     │
  │      ▲                                    │          │
  │      │         ┌──────────┐               ▼          │
  │      │         │  Revert  │◄── worse ── Compare      │
  │      │         └──────────┘               │          │
  │      │                                better         │
  │      │                                    │          │
  │      └──────────── Commit ◄───────────────┘          │
  │                                                      │
  └─────────────────────────────────────────────────────┘
```

## Quick start

```bash
cd autosweep && pip install -e .
export ANTHROPIC_API_KEY="sk-ant-..."
autosweep quality --repo /path/to/project --budget 10
```

## Modes

| Command | Description |
|---------|-------------|
| `autosweep quality` | Fix linter errors, type issues, and warnings via scanner-driven loop |
| `autosweep security` | Phase A: fix known vulnerability patterns. Phase B: adversarial LLM pentesting |
| `autosweep sweep` | Both quality + security combined (60/40 budget split) |

## Supported languages

| Language | Scanners | Tests |
|----------|----------|-------|
| Python | ruff, mypy, bandit | pytest |
| PHP | phpstan, composer audit | phpunit |
| PHP (Drupal) | Above + Playwright exploit tests against live ddev instances | phpunit + exploit suite |

## Documentation

| Document | Description |
|----------|-------------|
| [Getting started](docs/getting-started.md) | Installation, first sweep, configuration |
| [How it works](docs/how-it-works.md) | Autoresearch methodology, metrics, safety mechanisms |
| [CLI reference](docs/cli-reference.md) | Commands, flags, exit codes, environment variables |
| [Exploit testing](docs/exploit-testing.md) | Playwright-based exploit system for web applications |
| [Reports](docs/reports.md) | Report formats, interpretation, output artifacts |
| [Architecture](docs/architecture.md) | Internals, module structure, key interfaces |
| [Example: Drupal/Next blind audit](docs/examples/drupal-next-blind-audit.md) | Real case study of blind security testing |
| [Contributing](docs/CONTRIBUTING.md) | Development setup, coding standards, extension points |

## Autoresearch credit

Autosweep is built on the autoresearch concept by [Andrej Karpathy](https://github.com/karpathy/autoresearch) — an autonomous loop where an LLM iteratively improves a measurable target. The original autoresearch targets ML training performance; Autosweep adapts the same loop to code quality and security metrics. The core principle is the same: measure, improve, verify, commit, repeat.

## Requirements

- Python 3.10+
- Git 2.0+
- `ANTHROPIC_API_KEY` environment variable (or Claude Code CLI for subscription-based usage)
- Docker + ddev + Playwright (only for exploit testing)

## License

MIT
