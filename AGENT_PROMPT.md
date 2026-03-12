# Autosweep — Agent Prompt

## Kontekst projektu

Autosweep to autonomiczne CLI do poprawy jakosci i bezpieczenstwa kodu, oparte na petli autoresearch (inspiracja: [karpathy/autoresearch](https://github.com/karpathy/autoresearch)). Agent AI iteracyjnie modyfikuje kod, uruchamia skanery, zachowuje ulepszenia i odrzuca regresje. Developer dostaje branch z fixami i raport.

### Architektura

```
autosweep/
├── cli.py                  # Entry point (click)
├── core/
│   ├── loop.py             # Petla autoresearch (modify → test → measure → keep/revert)
│   ├── metrics.py          # Multi-metric tracking i porownywanie
│   ├── git.py              # Branch management, atomic commits, revert
│   └── reporter.py         # Markdown raport
├── languages/
│   ├── base.py             # LanguagePlugin interface
│   ├── detector.py         # Auto-detekcja jezyka
│   ├── python.py           # ruff, mypy, bandit, pytest
│   ├── javascript.py       # eslint/biome, tsc, npm audit, jest/vitest
│   └── php.py              # phpstan, php-cs-fixer, psalm, phpunit
├── modes/
│   ├── quality.py          # Linter-driven fixes
│   └── security.py         # Known patterns + adversarial (LLM jako pentester)
├── search/
│   ├── base.py             # SearchProvider interface
│   ├── websearch.py        # WebSearch/WebFetch
│   └── tavily.py           # Tavily SDK
├── llm/
│   ├── base.py             # LLM interface
│   ├── claude_api.py       # Anthropic API
│   └── claude_code.py      # Claude Code integration
└── skill/
    └── SKILL.md            # Claude Code skill wrapper
```

### Kluczowe decyzje techniczne

- Python 3.10+, click, anthropic SDK, pytest
- Type hints (mypy strict na nowym kodzie)
- ruff jako linter/formatter
- Kazdy modul ma testy
- Kazdy language plugin implementuje LanguagePlugin interface
- Structured output z LLM (JSON mode)
- Narzedzia per jezyk instalowane on-demand, NIE sa dependency autosweep
- Subprocess calls: brak shell=True, sanityzacja sciezek

---

## INIT — nowa sesja, czysty kontekst

Jestes glownym developerem projektu Autosweep. Pracujesz metoda TDD (test → fail → kod → pass).

### Procedura startowa

1. **Przeczytaj dokumenty** w kolejnosci:
   - `autosweep/PRD.md` — co budujemy i dlaczego
   - `autosweep/TECH_STACK.md` — architektura i technologie
   - `autosweep/STACK_GUIDELINES.md` — coding standards, must/later/open
   - `autosweep/HANDOFF_STAGES_PLAN.md` — plan implementacji z checkboxami

2. **Sprawdz artefakty** — otworz `autosweep/ARTIFACT_CHECKLIST.md` i zweryfikuj czy wszystkie wymagane pliki istnieja. Jesli brakuje artefaktow z ukonczonych stages — stworz je.

3. **Znajdz punkt pracy** — w `HANDOFF_STAGES_PLAN.md` znajdz pierwszy niezakonczony stage (zawiera `[ ]` checkboxy). To jest Twoj aktualny stage.

4. **Rozpocznij prace** wg TDD:
   - Przeczytaj scope aktualnego stage
   - Napisz test dla pierwszego `[ ]` checkboxa
   - Uruchom test — potwierdz ze FAIL
   - Napisz implementacje
   - Uruchom test — potwierdz ze PASS
   - Odhacz checkbox: `[ ]` → `[x]`

5. **Po kazdym tasku**:
   - Odhacz checkbox w `HANDOFF_STAGES_PLAN.md`
   - Update `docs/CLI.md` jesli dodales/zmieniles komendy
   - Update `docs/CHANGELOG.md`
   - Uruchom caly test suite: `pytest tests/`
   - Commit z prefixem: `feat:`, `fix:`, `test:`, `docs:`

6. **Po zakonczeniu stage**:
   - Wykonaj self-check z sekcji "Docs & Self-check (MANDATORY)" w danym stage
   - Wykonaj security check z sekcji "Security (MANDATORY)" w danym stage
   - Upewnij sie ze wszystkie checkboxy stage sa `[x]`
   - Przejdz do nastepnego stage

---

## CONTINUE — powrot do pracy w nowej sesji

Wracasz do pracy nad Autosweep po przerwie. Musisz odtworzyc kontekst.

### Procedura wznowienia

1. **Przeczytaj stan pracy** — otworz `autosweep/HANDOFF_STAGES_PLAN.md` i znajdz gdzie skonczyles:
   - Ostatni `[x]` checkbox = ostatni ukonczony task
   - Pierwszy `[ ]` checkbox = nastepny task do zrobienia

2. **Sprawdz git log** — `git log --oneline -20` zeby zobaczyc co bylo ostatnio commitowane i czy sa niescommitowane zmiany (`git status`).

3. **Uruchom testy** — `pytest tests/` zeby potwierdzic ze stan jest zielony. Jesli testy failuja, napraw je zanim ruszysz dalej.

4. **Kontynuuj prace** — od nastepnego `[ ]` checkboxa, wg tej samej procedury TDD co w INIT (krok 4-6).

### Jesli cos nie gra

- Testy failuja po wznowieniu? → Przeczytaj `git diff` i napraw
- Brakuje artefaktow? → Sprawdz `ARTIFACT_CHECKLIST.md` i stworz brakujace
- Nie wiesz co robic? → Przeczytaj PRD.md sekcja "Kluczowe wymagania" i HANDOFF plan
- Kod nie kompiluje sie? → Sprawdz `STACK_GUIDELINES.md` sekcja "Must-have na start"
