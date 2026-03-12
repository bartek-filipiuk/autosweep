# Autosweep — Tech Stack

## Architektura

```
autosweep/
├── cli.py                  # Entry point, argument parsing (click/argparse)
├── core/
│   ├── loop.py             # Petla autoresearch (uniwersalna)
│   ├── metrics.py          # Multi-metric tracking i porownywanie
│   ├── git.py              # Branch management, atomic commits, revert
│   └── reporter.py         # Markdown raport generowanie
├── languages/
│   ├── base.py             # LanguagePlugin interface
│   ├── detector.py         # Auto-detekcja jezyka z pliku repo
│   ├── python.py           # ruff, mypy, bandit, pytest
│   ├── javascript.py       # eslint/biome, tsc, npm audit, jest/vitest
│   └── php.py              # phpstan, php-cs-fixer, psalm, composer audit, phpunit
├── modes/
│   ├── quality.py          # Quality sweep — linter-driven fixes
│   └── security.py         # Adversarial security — LLM jako pentester
├── search/
│   ├── base.py             # SearchProvider interface
│   ├── websearch.py        # WebSearch/WebFetch (Claude Code built-in)
│   └── tavily.py           # Tavily integration (pozniejszy slice)
├── llm/
│   ├── base.py             # LLM interface
│   ├── claude_api.py       # Anthropic API (standalone CLI)
│   └── claude_code.py      # Claude Code integration (skill mode)
└── skill/
    └── SKILL.md            # Claude Code skill wrapper
```

## Jezyk i runtime

| Komponent | Technologia | Dlaczego |
|-----------|------------|----------|
| **CLI** | Python 3.10+ | Uniwersalny, ten sam jezyk co nanochat |
| **Argument parsing** | `click` | Lepszy niz argparse dla subcommands |
| **LLM** | Anthropic SDK (`anthropic`) | Claude Opus/Sonnet przez API |
| **Git** | `subprocess` → `git` | Prostota, brak dodatkowych dep |
| **Web search** | WebSearch/WebFetch (skill) lub `httpx` (CLI) | Wbudowane w Claude Code |
| **Testy** | `pytest` | Standard |

## Language Plugins — narzedzia per jezyk

### Python
| Narzedzie | Rola | Instalacja | Metryka |
|-----------|------|-----------|---------|
| `ruff` | Linting + formatting | `pip install ruff` | errors + warnings count |
| `mypy` | Type checking | `pip install mypy` | type errors count |
| `bandit` | Security (known patterns) | `pip install bandit` | security findings count |
| `radon` | Complexity | `pip install radon` | functions with CC>10 |
| `pytest` | Testy (hard gate) | juz zainstalowany | pass/fail |

### JavaScript / TypeScript
| Narzedzie | Rola | Instalacja | Metryka |
|-----------|------|-----------|---------|
| `eslint` lub `biome` | Linting | `npx eslint` / `npx @biomejs/biome` | errors + warnings count |
| `tsc` | Type checking (TS) | `npx tsc` | type errors count |
| `npm audit` | Security dependencies | wbudowane | vulnerabilities count |
| `jest`/`vitest`/`mocha` | Testy (hard gate) | auto-detect z package.json | pass/fail |

### PHP
| Narzedzie | Rola | Instalacja | Metryka |
|-----------|------|-----------|---------|
| `phpstan` | Static analysis | `composer require --dev phpstan/phpstan` | errors count (level 0-9) |
| `php-cs-fixer` | Formatting | `composer require --dev friendsofphp/php-cs-fixer` | fixable issues count |
| `psalm` | Type checking | `composer require --dev vimeo/psalm` | errors count |
| `composer audit` | Security dependencies | wbudowane | vulnerabilities count |
| `phpunit` | Testy (hard gate) | auto-detect | pass/fail |

## LLM — modele i koszt

| Tryb | Model | Koszt/eksperyment | Kiedy |
|------|-------|-------------------|-------|
| **CLI standalone** | Claude Opus 4.6 (API) | ~$0.05-0.10 | Domyslny, najlepsza jakosc |
| **CLI budget** | Claude Sonnet 4.6 (API) | ~$0.01-0.03 | `--model sonnet` |
| **Skill mode** | Biezacy model Claude Code | $0 (wliczony w sesje) | `/autosweep` w Claude Code |
| **(Przyszlosc)** | Mini model d24 (lokalny) | $0 | Po wytrenowaniu |

## Wymagania systemowe

| Komponent | Minimum | Rekomendowane |
|-----------|---------|---------------|
| Python | 3.10+ | 3.12+ |
| Git | 2.0+ | 2.40+ |
| RAM | 2 GB | 8 GB |
| Dysk | 100 MB (autosweep) | + narzedzia per jezyk |
| GPU | Nie wymagane | — |
| Siec | Wymagana (LLM API + web search) | — |

## Zaleznosci Python (autosweep)

```
# Core
click>=8.0
anthropic>=0.40.0
httpx>=0.27.0

# Dev
pytest>=8.0
```

Narzedzia per jezyk (ruff, mypy, eslint, phpstan, ...) sa instalowane on-demand,
NIE sa dependency autosweep. Autosweep wykrywa i instaluje je automatycznie.

## Rozwazone alternatywy

| Decyzja | Wybor | Alternatywy | Dlaczego tak |
|---------|-------|-------------|-------------|
| **CLI framework** | `click` | `typer`, `argparse` | Click jest dojrzaly, ma subcommands natywnie. Typer zalezy od click pod spodem. Argparse jest verbose. |
| **LLM provider** | Anthropic (Claude) | OpenAI, Ollama, LiteLLM | Claude Opus/Sonnet ma najlepsza jakosc kodu. Integracja z Claude Code. Mozliwosc lokalnego modelu (nanochat d24) w przyszlosci. |
| **HTTP client** | `httpx` | `requests`, `aiohttp` | httpx jest nowszy, async-ready, lepsze API. Requests jest sync-only. |
| **Linter** | `ruff` | `flake8`, `pylint` | ruff jest >100x szybszy, zastepuje flake8+isort+pycodestyle. Jeden tool zamiast trzech. |
| **Type checker** | `mypy` | `pyright`, `pytype` | mypy jest standardem, najlepsza dokumentacja. Pyright szybszy ale wymaga Node.js. |
| **Formatter** | `ruff format` | `black` | ruff format jest drop-in replacement dla black, nie dodaje dodatkowej dependency. |
| **Git operations** | `subprocess` → git | `GitPython`, `pygit2` | Mniej dependency, pelna kontrola, prostsze debugowanie. GitPython dodaje duza dependency. |
| **Test framework** | `pytest` | `unittest`, `nose2` | pytest jest standardem, fixtures, parametrize, plugins. |

## Przyszla integracja

| Komponent | Slice | Technologia |
|-----------|-------|-------------|
| Tavily search | 6 | `tavily-python` SDK |
| Go plugin | 7 | `golangci-lint`, `govulncheck` |
| Rust plugin | 7 | `clippy`, `cargo-audit` |
| Mini model d24 | post-training | nanochat engine.py |
| CI/CD integration | v2 | GitHub Actions workflow |
