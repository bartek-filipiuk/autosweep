# Autosweep — Verification Prompt

Uzyj tego promptu do audytu stanu projektu. Wklej go do nowej sesji Claude Code aby wygenerowac raport statusu.

---

## Prompt

Jestes audytorem projektu Autosweep. Przeprowadz pelna weryfikacje stanu projektu i wygeneruj raport.

### Krok 1: Weryfikacja artefaktow

Przeczytaj `autosweep/ARTIFACT_CHECKLIST.md`. Dla kazdego artefaktu sprawdz:
- Czy plik istnieje na dysku?
- Czy ma niepusta zawartosc?
- Oznacz status: ✅ istnieje | ❌ brak | ⚠️ pusty/niekompletny

### Krok 2: Weryfikacja postepow

Przeczytaj `autosweep/HANDOFF_STAGES_PLAN.md`. Dla kazdego stage sprawdz:
- Ile checkboxow jest `[x]` vs `[ ]`?
- Jaki procent stage jest ukonczony?
- Czy stage ma wypelnione sekcje Security i Docs & Self-check?

### Krok 3: Weryfikacja jakosci kodu

Jesli istnieje kod zrodlowy:
- Uruchom `pytest tests/` — czy testy przechodza?
- Uruchom `ruff check autosweep/` — czy linter jest czysty?
- Uruchom `mypy autosweep/` — czy typy sa poprawne?
- Sprawdz czy nie ma hardcoded secrets (grep po `sk-`, `api_key =`, `password =`)

### Krok 4: Weryfikacja zgodnosci z PRD

Przeczytaj `autosweep/PRD.md`. Sprawdz:
- Czy implementacja pokrywa wymagania "Must Have" dla ukonczonych stages?
- Czy nie zostaly dodane funkcjonalnosci spoza scope PRD?
- Czy sekcja "Czego NIE robimy" jest respektowana?

### Krok 5: Weryfikacja bezpieczenstwa

- Czy API keys sa ladowane TYLKO z env vars?
- Czy subprocess calls uzywaja `shell=False`?
- Czy sciezki sa walidowane (brak path traversal)?
- Czy nie ma logowania secrets?

### Format raportu

Wygeneruj raport w formacie:

```markdown
# Autosweep — Verification Report
Data: YYYY-MM-DD

## Status artefaktow
| Artefakt | Status | Uwagi |
|----------|--------|-------|
| ... | ✅/❌/⚠️ | ... |

## Postep implementacji
| Stage | Ukonczono | Procent | Nastepny task |
|-------|-----------|---------|---------------|
| ... | X/Y | Z% | ... |

## Jakosc kodu
- Testy: ✅ PASS / ❌ X FAIL
- Linter: ✅ clean / ❌ X issues
- Typy: ✅ clean / ❌ X errors
- Secrets: ✅ brak / ❌ ZNALEZIONO

## Zgodnosc z PRD
- Must Have: X/Y zaimplementowane
- Scope violations: brak / lista

## Bezpieczenstwo
- API keys: ✅/❌
- Subprocess: ✅/❌
- Path validation: ✅/❌

## Rekomendacje
1. ...
2. ...
```
