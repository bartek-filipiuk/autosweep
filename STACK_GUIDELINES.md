# Autosweep — Stack Guidelines

## Must-have na start

### Jezyk i narzedzia
- Python 3.10+ (kompatybilnosc z typowymi srodowiskami dev)
- `click` >= 8.0 — CLI framework z subcommands
- `anthropic` >= 0.40.0 — Claude API SDK
- `httpx` >= 0.27.0 — HTTP client (fallback web search w standalone mode)
- `pytest` >= 8.0 — framework testowy

### Coding standards
- Type hints na calym nowym kodzie (mypy strict)
- `ruff` jako jedyny linter i formatter (ruff check + ruff format)
- Ruff config w `pyproject.toml` (nie osobny plik)
- Docstringi: tylko na publicznych interfejsach (base classes, CLI commands)
- Nie dodawaj komentarzy do oczywistego kodu

### Testy
- Kazdy modul ma testy w `tests/` (mirror struktury: `tests/core/`, `tests/languages/`, ...)
- Nazewnictwo: `test_{modul}.py`, funkcje `test_{co_testuje}_{scenariusz}`
- TDD flow: test → fail → kod → pass
- Testy nie wymagaja sieci ani API keys (mockuj LLM i web search)
- Hard gate: `pytest tests/` musi przechodzic przed kazdym commitem

### Security
- API key do Anthropic TYLKO z env var `ANTHROPIC_API_KEY`, nigdy hardcoded
- Subprocess calls: zawsze `shell=False`, lista argumentow zamiast stringa
- Sciezki plikow: walidacja i sanityzacja (brak path traversal)
- Nie loguj secrets (API keys, tokeny) nawet w debug mode
- Input CLI: walidacja typow i zakresow (--budget > 0, --repo musi istniec)

### Architektura
- Kazdy language plugin implementuje `LanguagePlugin` interface z `languages/base.py`
- Kazdy search provider implementuje `SearchProvider` interface z `search/base.py`
- Structured output z LLM: JSON mode, parsowany przez Pydantic lub dataclasses
- Metric comparison: accept jesli >=1 metryka spadla i zadna nie wzrosla
- Git operations: nigdy nie pushuj, nigdy nie ruszaj master/main

## Dobrze dodac pozniej

- `tavily-python` SDK (slice 6 — lepsza jakosc web search)
- `rich` library (ladniejszy terminal output: progress bars, tabele, kolory)
- Pre-commit hooks (ruff + mypy automatycznie przed commitem)
- GitHub Actions CI (pytest + ruff + mypy na PR)
- `py.typed` marker (PEP 561 — typ annotations widoczne dla uzytkownikow)

## Otwarte decyzje

- **Config file vs flagi CLI**: Czy `.autosweep.yml` powinien istniec od slice 1 czy tylko flagi CLI na start? Flagi sa prostsze, config pozwala na per-projekt ustawienia.
- **Cache web search**: In-memory (prosty, ginie po sesji) vs SQLite (persystentny, wiecej kodu)? Na start in-memory, SQLite pozniej jesli potrzebne.
- **Dry-run mode**: Od slice 1 (wiecej pracy na start) czy slice 7 (polish phase)? Plan zaklada slice 7.
- **Error recovery**: Czy po krytycznym bledzie (np. LLM timeout) kontynuowac z nastepnym eksperymentem czy przerwac? Na start: przerwij z raportem czesciowym.
