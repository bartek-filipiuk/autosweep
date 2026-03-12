# Autosweep — Artifact Checklist

Dostosowana do projektu CLI (bez Dockerfile, docker-compose, Caddyfile).

## Dokumentacja planowania

| Artefakt | Status | Opis |
|----------|--------|------|
| `PRD.md` | [ ] | Product Requirements Document |
| `TECH_STACK.md` | [ ] | Architektura, technologie, zaleznosci |
| `STACK_GUIDELINES.md` | [ ] | Coding standards, must/later/open |
| `HANDOFF_STAGES_PLAN.md` | [ ] | Plan implementacji z checkboxami per stage |
| `ARTIFACT_CHECKLIST.md` | [ ] | Ten plik |
| `VERIFICATION_PROMPT.md` | [ ] | Prompt audytowy do weryfikacji postepow |
| `AGENT_PROMPT.md` | [ ] | Init + continue prompt dla agenta |

## Kod zrodlowy

| Artefakt | Stage | Status | Opis |
|----------|-------|--------|------|
| `pyproject.toml` | 1 | [ ] | Dependencies, metadata, ruff config |
| `autosweep/cli.py` | 1 | [ ] | Entry point CLI (click) |
| `autosweep/core/loop.py` | 1 | [ ] | Petla autoresearch |
| `autosweep/core/metrics.py` | 1 | [ ] | Multi-metric tracking |
| `autosweep/core/git.py` | 1 | [ ] | Branch, commit, revert |
| `autosweep/core/reporter.py` | 1 | [ ] | Markdown raport |
| `autosweep/languages/base.py` | 1 | [ ] | LanguagePlugin interface |
| `autosweep/languages/detector.py` | 1 | [ ] | Auto-detekcja jezyka |
| `autosweep/languages/python.py` | 1 | [ ] | Python plugin |
| `autosweep/languages/javascript.py` | 2 | [ ] | JS/TS plugin |
| `autosweep/languages/php.py` | 2 | [ ] | PHP plugin |
| `autosweep/modes/quality.py` | 1 | [ ] | Quality sweep mode |
| `autosweep/modes/security.py` | 3 | [ ] | Security mode |
| `autosweep/search/base.py` | 4 | [ ] | SearchProvider interface |
| `autosweep/search/websearch.py` | 4 | [ ] | WebSearch/WebFetch |
| `autosweep/search/tavily.py` | 6 | [ ] | Tavily integration |
| `autosweep/llm/base.py` | 1 | [ ] | LLM interface |
| `autosweep/llm/claude_api.py` | 1 | [ ] | Anthropic API |
| `autosweep/llm/claude_code.py` | 5 | [ ] | Claude Code integration |
| `autosweep/skill/SKILL.md` | 5 | [ ] | Claude Code skill |
| `autosweep/languages/go.py` | 7 | [ ] | Go plugin |
| `autosweep/languages/rust.py` | 7 | [ ] | Rust plugin |

## Testy

| Artefakt | Stage | Status | Opis |
|----------|-------|--------|------|
| `tests/` directory | 1 | [ ] | Katalog testow |
| `tests/core/test_loop.py` | 1 | [ ] | Testy core loop |
| `tests/core/test_metrics.py` | 1 | [ ] | Testy metryk |
| `tests/core/test_git.py` | 1 | [ ] | Testy git operations |
| `tests/core/test_reporter.py` | 1 | [ ] | Testy reportera |
| `tests/languages/test_detector.py` | 1 | [ ] | Testy detektora jezyka |
| `tests/languages/test_python.py` | 1 | [ ] | Testy Python plugin |
| `tests/languages/test_javascript.py` | 2 | [ ] | Testy JS/TS plugin |
| `tests/languages/test_php.py` | 2 | [ ] | Testy PHP plugin |
| `tests/modes/test_quality.py` | 1 | [ ] | Testy quality mode |
| `tests/modes/test_security.py` | 3 | [ ] | Testy security mode |
| `tests/search/test_websearch.py` | 4 | [ ] | Testy web search |
| `tests/search/test_tavily.py` | 6 | [ ] | Testy Tavily |

## Dokumentacja uzytkownika

| Artefakt | Stage | Status | Opis |
|----------|-------|--------|------|
| `docs/README.md` | 1 | [ ] | Glowna dokumentacja projektu |
| `docs/CLI.md` | 1 | [ ] | CLI reference (komendy, flagi, exit codes) |
| `docs/CHANGELOG.md` | 1 | [ ] | Historia zmian |

## Pliki konfiguracyjne

| Artefakt | Stage | Status | Opis |
|----------|-------|--------|------|
| `.gitignore` | 1 | [ ] | Git ignore rules |

## Weryfikacja

Aby zweryfikowac kompletnosc artefaktow dla danego stage:
1. Filtruj tabele powyzej po kolumnie "Stage"
2. Sprawdz czy wszystkie `[ ]` dla tego stage sa `[x]`
3. Jesli brakuje artefaktu — stworz go
