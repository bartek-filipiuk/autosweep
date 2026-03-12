# Autosweep — Handoff Stages Plan

Vertical slices — po kazdym stage masz dzialajace narzedzie z nowa funkcjonalnoscia.
Kazdy stage zawiera obowiazkowe sekcje Security i Docs & Self-check.

---

## Stage 1: Core Loop + Python Plugin + CLI (~2 dni)

**Cel**: `autosweep quality --repo .` dziala na repo Python — naprawia linter issues, generuje raport.

### 1.1 Szkielet projektu
- [x] Utworz strukture katalogow (`autosweep/core/`, `languages/`, `modes/`, `search/`, `llm/`, `skill/`)
- [x] `pyproject.toml` z dependencies (click, anthropic, httpx)
- [x] Entry point `cli.py` z subcommands: `quality`, `security`, `sweep`
- [x] Plik konfiguracyjny `.autosweep.yml` (opcjonalny, overrides per projekt)

### 1.2 Core Loop
- [x] `core/loop.py` — glowna petla autoresearch:
  - [x] Baseline: uruchom skanery → zapisz metryki
  - [x] Petla N eksperymentow:
    - [x] LLM wybiera issue do naprawy
    - [x] LLM generuje fix (patch/edit)
    - [x] Uruchom testy → fail? revert
    - [x] Uruchom skanery → metryki gorsze? revert
    - [x] Metryki lepsze + testy pass → git commit
  - [x] Raport koncowy
- [x] `core/metrics.py` — multi-metric tracking:
  - [x] Struktura MetricSnapshot (dict[str, int])
  - [x] Porownanie: >=1 spadla, zadna nie wzrosla → accept
  - [x] Historia metryk per eksperyment
- [x] `core/git.py` — operacje git:
  - [x] Utworz branch `autosweep/quality-YYYY-MM-DD`
  - [x] Atomic commit z prefixem (`fix:`, `security:`, `test:`)
  - [x] Revert ostatniej zmiany (git checkout file)
  - [x] Zabezpieczenie: nigdy nie pushuj, nigdy nie ruszaj master

### 1.3 LLM Interface
- [x] `llm/base.py` — abstrakcyjny interface:
  - [x] `analyze_issues(code, metrics, history) → suggestion`
  - [x] `generate_fix(file, issue, context) → patch`
- [x] `llm/claude_api.py` — implementacja Anthropic API:
  - [x] System prompt z rola "code quality expert"
  - [x] Structured output: plik, reasoning, zmiana
  - [x] Obsluga bledow API (rate limit, timeout)

### 1.4 Python Plugin
- [x] `languages/base.py` — LanguagePlugin interface:
  - [x] `detect(path) → bool`
  - [x] `get_tools() → list[Tool]`
  - [x] `install_tools() → None`
  - [x] `run_tests(path) → RunResult`
  - [x] `run_scanners(path) → MetricSnapshot`
- [x] `languages/detector.py` — auto-detekcja jezyka z plikow w repo
- [x] `languages/python.py`:
  - [x] Detekcja: `pyproject.toml` / `setup.py` / `requirements.txt` / `*.py`
  - [x] Narzedzia: ruff, mypy, bandit, radon
  - [x] Auto-install brakujacych narzedzi (pip install w venv)
  - [x] Parsowanie outputu kazdego narzedzia → MetricSnapshot
  - [x] Uruchomienie testow: pytest (auto-detect conftest.py/pytest.ini)

### 1.5 Quality Mode
- [x] `modes/quality.py`:
  - [x] Orkiestracja: plugin.run_scanners() → loop → plugin.run_tests()
  - [x] Logika wyboru nastepnego issue (priorytet: errors > warnings > complexity)

### 1.6 Reporter
- [x] `core/reporter.py`:
  - [x] Markdown raport: summary table, lista zmian, statystyki eksperymentow
  - [x] Zapis do `autosweep-report-YYYY-MM-DD.md`
  - [x] Verbose log (kazdy eksperyment: co probowal, wynik)

### 1.7 CLI
- [x] `cli.py`:
  - [x] `autosweep quality --repo . --budget 50 --lang auto --verbose`
  - [x] Progress bar / spinner podczas eksperymentow
  - [x] Kolorowy output (sukces/porazka/revert)
  - [x] Exit code: 0 = ulepszono, 1 = brak zmian, 2 = blad

### Security (MANDATORY)
- [x] API key do Anthropic tylko z env var `ANTHROPIC_API_KEY`, nigdy hardcoded
- [x] Walidacja inputu CLI (`--repo` musi istniec, `--budget` > 0)
- [x] Subprocess calls: brak `shell=True`, sanityzacja sciezek
- [x] Test security: co jesli repo path zawiera spacje/special chars?

### Docs & Self-check (MANDATORY)
- [x] Stworz `docs/README.md` (opis projektu, instalacja, quick start)
- [x] Stworz `docs/CLI.md` (komendy, flagi, exit codes)
- [x] Stworz `docs/CHANGELOG.md` (pierwsza wersja)
- [x] Stworz `.gitignore` (Python: __pycache__, .venv, *.pyc, .mypy_cache, .ruff_cache)
- [x] Self-check: wszystkie checkboxy stage → `[x]`
- [x] Self-check: zgodnosc scope z PRD
- [x] Self-check: brak hardcoded secrets

### Definicja DONE stage 1:
```bash
autosweep quality --repo /path/to/python-project --budget 10
# → Branch autosweep/quality-2026-03-10 z commitami
# → autosweep-report-2026-03-10.md z wynikami
# → Mniej linter errors/warnings niz przed uruchomieniem
```

---

## Stage 2: JS/TS + PHP Plugins (~1 dzien)

**Cel**: autosweep dziala na projektach JavaScript/TypeScript i PHP.

### 2.1 JavaScript/TypeScript Plugin
- [ ] `languages/javascript.py`:
  - [ ] Detekcja: `package.json` / `tsconfig.json`
  - [ ] Auto-detect test runnera: jest / vitest / mocha (z package.json scripts)
  - [ ] Auto-detect lintera: eslint / biome (z package.json devDependencies)
  - [ ] Narzedzia: eslint/biome, tsc --noEmit, npm audit
  - [ ] Auto-install: `npx` dla jednorazowych, `npm i -D` dla konfigurowalnych
  - [ ] Parsowanie outputu → MetricSnapshot

### 2.2 PHP Plugin
- [x] `languages/php.py`:
  - [x] Detekcja: `composer.json` / `*.php`
  - [x] Narzedzia: phpstan, php-cs-fixer, composer audit
  - [x] Auto-install: `composer require --dev`
  - [x] Auto-detect test runnera: phpunit (vendor/bin/phpunit)
  - [x] Parsowanie outputu → MetricSnapshot

### 2.3 Multi-language support
- [x] `languages/detector.py` update: wykryj wiele jezykow w jednym repo
- [ ] `core/loop.py` update: uruchom skanery dla wszystkich wykrytych jezykow
- [ ] Merge metryk z wielu pluginow w jeden MetricSnapshot

### Security (MANDATORY)
- [x] Walidacja outputu composer audit (parsowanie JSON, nie shell)
- [x] Auto-install: nie instaluj pakietow z niezaufanych zrodel
- [x] Subprocess calls: composer bez `shell=True`
- [x] Test: malformed JSON z phpstan/composer audit nie crashuje

### Docs & Self-check (MANDATORY)
- [ ] Update `docs/CLI.md` (nowe `--lang` opcje)
- [ ] Update `docs/CHANGELOG.md`
- [ ] Self-check: wszystkie checkboxy stage → `[x]`
- [ ] Self-check: zgodnosc scope z PRD
- [ ] Self-check: brak hardcoded secrets

### Definicja DONE stage 2:
```bash
autosweep quality --repo /path/to/nextjs-project --budget 10  # dziala
autosweep quality --repo /path/to/laravel-project --budget 10 # dziala
autosweep quality --repo /path/to/monorepo --budget 10        # Python+JS razem
```

---

## Stage 3: Security Mode (~2 dni)

**Cel**: `autosweep security` dziala — known patterns + adversarial discovery.

### 3.1 Known Patterns (Phase A)
- [x] `modes/security.py`:
  - [x] Uruchom security skanery per jezyk (bandit, npm audit, composer audit)
  - [x] Zbierz wyniki → MetricSnapshot (security-specific)
  - [x] Petla autoresearch: LLM naprawia znalezione issues
  - [x] Commit z prefixem `security:` (via LoopConfig.commit_prefix)

### 3.2 Adversarial Discovery (Phase B)
- [x] LLM prompt: "Jestes pentesterem. Analizuj kod, zaproponuj hipoteze ataku."
- [x] Checklist kategorii atakow (10 categories in ATTACK_CATEGORIES)
- [x] LLM generuje proof-of-concept test (pytest/jest/phpunit)
- [x] Uruchom exploit test:
  - [x] Test przechodzi → podatnosc potwierdzona → zapisz regression test
  - [x] Test nie przechodzi → falszywy alarm → nastepna hipoteza
- [x] Zachowaj exploit testy jako regression w `tests/security/`

### 3.3 Security Reporter
- [x] Rozszerzenie raportu o sekcje Security:
  - [x] Tabela znalezionych podatnosci (severity, type, file, status)
  - [x] Lista dodanych regression testow
  - [x] Statystyki: ile hipotez testowano, ile potwierdzonych
  - [x] Issues "MANUAL REVIEW" — LLM znalazl ale fix zbyt ryzykowny

### 3.4 CLI update
- [x] `autosweep security --repo . --budget 30`
- [x] `autosweep sweep --repo . --budget 50` (quality + security razem)

### Security (MANDATORY)
- [x] Adversarial testy: _is_exploit_test_safe() blokuje destrukcyjne operacje
- [x] Exploit testy nie moga uszkodzic systemu (brak os.remove, shutil.rmtree, etc.)
- [x] Raport security: findings bez raw exploit code
- [x] LLM prompt injection: walidacja exploit test code przed wykonaniem

### Docs & Self-check (MANDATORY)
- [x] Update `docs/CLI.md` (nowe komendy: `security`, `sweep`)
- [x] Update `docs/CHANGELOG.md`
- [x] Self-check: wszystkie checkboxy stage → `[x]`
- [x] Self-check: zgodnosc scope z PRD
- [x] Self-check: brak hardcoded secrets

### Definicja DONE stage 3:
```bash
autosweep security --repo /path/to/webapp --budget 20
# → Znalezione i naprawione known security issues
# → Przynajmniej 1 adversarial hypothesis przetestowana
# → Regression testy w tests/security/
# → Security sekcja w raporcie
```

---

## Stage 4: Web Search + Best Practices (~1 dzien)

**Cel**: autosweep szuka w sieci aktualnych best practices i CVE dla konkretnego stosu.

### 4.1 Search Interface
- [x] `search/base.py` — SearchProvider interface:
  - [x] `search(query) → list[SearchResult]`
  - [x] `fetch_url(url) → str` (markdown content)
- [x] `search/websearch.py` — implementacja HttpxSearchProvider:
  - [x] DuckDuckGo Instant Answer API via httpx
  - [x] SSRF prevention (_is_safe_url blocks internal/private IPs)

### 4.2 Best Practices Discovery
- [x] sanitize_query() — usuwa kod zrodlowy i sekrety z query
- [x] SearchCache — in-memory cache per sesje (nie szukaj tego samego dwa razy)
- [x] Cache.set(sensitive=True) → nie cachuj wrazzliwych danych

### 4.3 CVE Lookup (security mode)
- [x] extract_dependencies_python() — parsuje requirements.txt
- [x] extract_dependencies_php() — parsuje composer.lock
- [x] lookup_cves() — WebSearch "CVE {package} {version} vulnerability"
- [x] CVEReport.to_markdown() — tabela z findings do raportu
- [x] Deduplikacja CVE po cve_id

### 4.4 Kontekstowe fixy
- [x] Gdy LLM nie wie jak naprawic issue → web search po rozwiazanie
- [x] Dolacz link do zrodla w commit message

### Security (MANDATORY)
- [x] Web search: sanitize_query() usuwa kod zrodlowy i sekrety
- [x] CVE data: _CVE_PATTERN regex extrahuje tylko CVE IDs z wynikow
- [x] Cache: sensitive=True blokuje cachowanie wrazzliwych danych
- [x] URL fetch: _is_safe_url() blokuje localhost, private IPs, AWS metadata, file://

### Docs & Self-check (MANDATORY)
- [x] Update `docs/CLI.md`
- [x] Update `docs/CHANGELOG.md`
- [x] Self-check: wszystkie checkboxy stage → `[x]`
- [x] Self-check: zgodnosc scope z PRD
- [x] Self-check: brak hardcoded secrets

### Definicja DONE stage 4:
```bash
autosweep quality --repo /path/to/fastapi-app --budget 20
# → W raporcie: "Web Research Applied" z lista znalezionych best practices
# → Fixy bazujace na aktualnych docs/best practices (nie stale training data)

autosweep security --repo /path/to/fastapi-app --budget 20
# → W raporcie: "CVE Check" z lista sprawdzonych dependency
```

---

## Stage 5: Claude Code Skill (~0.5 dnia)

**Cel**: `/autosweep` dziala w Claude Code.

### 5.1 Skill file
- [x] `skill/SKILL.md`:
  - [x] Frontmatter: name, description (triggering conditions)
  - [x] Instrukcje: sprawdz instalacje, zapytaj o tryb, uruchom CLI, pokaz raport
- [x] Instalacja: symlink lub kopia do `.claude/skills/autosweep/SKILL.md`

### 5.2 Claude Code integration
- [x] Skill sprawdza czy `autosweep` CLI jest zainstalowane
- [x] Jesli nie — instaluje via `pip install -e ./autosweep`
- [x] Uruchamia `autosweep` via Bash z odpowiednimi flagami
- [x] Parsuje raport i prezentuje w sesji

### Security (MANDATORY)
- [x] Skill nie moze uruchamiac autosweep z `--repo /` (path traversal)
- [x] Skill nie moze pushowac zmian bez potwierdzenia uzytkownika
- [x] Instalacja: `pip install -e` tylko z lokalnej sciezki, nie z internetu

### Docs & Self-check (MANDATORY)
- [x] Update `docs/CLI.md` (sekcja "Claude Code Skill")
- [x] Update `docs/CHANGELOG.md`
- [x] Self-check: wszystkie checkboxy stage → `[x]`
- [x] Self-check: zgodnosc scope z PRD
- [x] Self-check: brak hardcoded secrets

### Definicja DONE stage 5:
```
User: /autosweep
Claude Code: "Wykrylem Python + FastAPI. Uruchamiam quality sweep z budzetem 50..."
[... praca ...]
Claude Code: "Gotowe. Zmniejszono warnings z 35 do 8. Branch: autosweep/quality-2026-03-10"
```

---

## Stage 6: Tavily Integration (~0.5 dnia)

**Cel**: Lepsza jakosc web search dzieki Tavily API.

### 6.1 Tavily provider
- [ ] `search/tavily.py`:
  - [ ] `tavily-python` SDK integration
  - [ ] `search_depth: "advanced"` dla lepszych wynikow
  - [ ] `include_answer: True` dla podsumowania
  - [ ] Fallback na WebSearch jesli brak API key

### 6.2 CLI update
- [ ] `--search-provider tavily|websearch|auto` (default: auto)
- [ ] Auto: uzyj Tavily jesli `TAVILY_API_KEY` ustawiony, inaczej WebSearch

### Security (MANDATORY)
- [ ] Tavily API key tylko z env var `TAVILY_API_KEY`, nigdy hardcoded
- [ ] Nie wysylaj kodu zrodlowego do Tavily (tylko query z nazwami pakietow)

### Docs & Self-check (MANDATORY)
- [ ] Update `docs/CLI.md` (nowe `--search-provider` opcje)
- [ ] Update `docs/CHANGELOG.md`
- [ ] Self-check: wszystkie checkboxy stage → `[x]`
- [ ] Self-check: zgodnosc scope z PRD
- [ ] Self-check: brak hardcoded secrets

### Definicja DONE stage 6:
```bash
TAVILY_API_KEY=xxx autosweep quality --repo . --budget 20
# → Lepsze wyniki web search (structured, pelne tresci)
# → Fallback na WebSearch gdy brak klucza
```

---

## Stage 7: Go/Rust + Polish (~1 dzien)

**Cel**: Wiecej jezykow, edge cases, stabilnosc.

### 7.1 Go Plugin
- [ ] `languages/go.py`:
  - [ ] Detekcja: `go.mod`
  - [ ] Narzedzia: golangci-lint, govulncheck, go test
  - [ ] Parsowanie outputu → MetricSnapshot

### 7.2 Rust Plugin
- [ ] `languages/rust.py`:
  - [ ] Detekcja: `Cargo.toml`
  - [ ] Narzedzia: clippy, cargo-audit, cargo test
  - [ ] Parsowanie outputu → MetricSnapshot

### 7.3 Polish
- [ ] Edge cases: puste repo, brak testow, brak narzedzi, timeout
- [ ] Graceful handling: LLM API down, rate limiting, network errors
- [ ] `--dry-run` mode (raport bez commitow)
- [ ] `--no-install` mode (nie instaluj narzedzi automatycznie)
- [ ] Lepsze error messages i troubleshooting hints
- [ ] `docs/README.md` update z pelna lista jezykow

### Security (MANDATORY)
- [ ] Go/Rust subprocess calls: brak `shell=True`
- [ ] `--dry-run`: upewnij sie ze NAPRAWDE nie commituje
- [ ] Edge case: timeout → nie zostawiaj repo w brudnym stanie (git checkout)

### Docs & Self-check (MANDATORY)
- [ ] Update `docs/CLI.md` (nowe jezyki, `--dry-run`, `--no-install`)
- [ ] Update `docs/CHANGELOG.md`
- [ ] Final review: `docs/README.md` pokrywa caly projekt
- [ ] Self-check: wszystkie checkboxy stage → `[x]`
- [ ] Self-check: zgodnosc scope z PRD
- [ ] Self-check: brak hardcoded secrets

### Definicja DONE stage 7:
```bash
autosweep quality --repo /path/to/go-project --budget 10   # dziala
autosweep quality --repo /path/to/rust-project --budget 10  # dziala
autosweep quality --repo . --dry-run                        # raport bez zmian
```

---

## Podsumowanie timeline

| Stage | Co | Czas | Kumulatywnie |
|-------|----|------|-------------|
| 1 | Core + Python + CLI | ~2 dni | 2 dni |
| 2 | JS/TS + PHP | ~1 dzien | 3 dni |
| 3 | Security mode | ~2 dni | 5 dni |
| 4 | Web search | ~1 dzien | 6 dni |
| 5 | Claude Code skill | ~0.5 dnia | 6.5 dni |
| 6 | Tavily | ~0.5 dnia | 7 dni |
| 7 | Go/Rust + polish | ~1 dzien | 8 dni |

**Po 2 dniach**: dzialajacy quality sweep na Python.
**Po 5 dniach**: quality + security na Python/JS/PHP.
**Po 8 dniach**: pelny system ze wszystkimi jezykami i featurami.
