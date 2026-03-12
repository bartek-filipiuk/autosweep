# Autosweep — Product Requirements Document

## Vision

Autonomiczne narzedzie do poprawy jakosci i bezpieczenstwa kodu, oparte na petli
autoresearch (Karpathy). Agent AI iteracyjnie modyfikuje kod, uruchamia skanery,
zachowuje ulepszenia i odrzuca regresje. Developer dostaje branch z fixami i raport.

## Problem

- Lintery mowia "tu jest problem" ale nie naprawiaja
- Security skanery generuja listy issues ale nie pisza fixow
- Code review jest manualny, czasochlonny, nieskalujacy sie
- Best practices zmieniaja sie z wersjami frameworkow — trudno nadazyc
- Deweloper musi recznie iterowac: napraw → uruchom → sprawdz → powtorz

## Rozwiazanie

CLI + Claude Code skill ktory autonomicznie:
1. Wykrywa jezyk i narzedzia jakosci
2. Uruchamia skanery → baseline metryk
3. Petla autoresearch: LLM naprawia issue → skanery → lepiej? zachowaj : cofnij
4. W trybie security: LLM probuje znalezc nowe podatnosci jako pentester
5. Szuka w sieci aktualnych best practices dla konkretnego stosu
6. Generuje raport i branch z atomowymi commitami

## Uzytkownicy

- **Developer indywidualny** — odpala na swoim repo, dostaje fixy overnight
- **Zespol** — integracja z CI/CD, automatyczny quality gate
- **(Przyszlosc) AaaS klient** — usługa optymalizacji kodu

## Kluczowe wymagania

### Must Have (Slice 1-3)
- [ ] Core loop autoresearch (modify → test → measure → keep/revert)
- [ ] Multi-metric tracking (errors, warnings, security, complexity, types)
- [ ] Hard gate: testy MUSZĄ przechodzic po kazdej zmianie
- [ ] Atomowe commity (1 zmiana = 1 commit)
- [ ] Auto-detekcja jezyka (Python, JS/TS, PHP)
- [ ] Language plugins z instalacja brakujacych narzedzi
- [ ] CLI interface z konfigurowalnymi opcjami
- [ ] Markdown raport (baseline → final, lista zmian, statystyki)
- [ ] Security mode: known patterns (skanery) + adversarial (LLM jako pentester)
- [ ] Regression testy z security mode zostaja w repo

### Should Have (Slice 4-5)
- [ ] Web search: best practices discovery dla konkretnego stosu/wersji
- [ ] Web search: CVE lookup dla dependency
- [ ] Cache wynikow web search per sesje
- [ ] Claude Code skill wrapper (`/autosweep`)

### Nice to Have (Slice 6-7)
- [ ] Tavily integration (lepsza jakosc search)
- [ ] Go plugin (golangci-lint, govulncheck)
- [ ] Rust plugin (clippy, cargo-audit)
- [ ] Dry-run mode (raport bez commitow)

## Metryki sukcesu

1. **Quality**: srednia redukcja linter warnings >50% per sesje
2. **Security**: znajdowanie >80% known patterns, >30% novel issues
3. **Safety**: 0% regresji (testy nigdy nie failuja po zakonczeniu)
4. **Szybkosc**: 50 eksperymentow w <30 minut (zalezne od testow)

## Czego NIE robimy

- Nie tworzymy PR automatycznie (developer decyduje)
- Nie pushujemy do remote (lokalne operacje)
- Nie modyfikujemy testow (chyba ze dodajemy security regression testy)
- Nie dodajemy nowych featurow do kodu — tylko jakoscowe ulepszenia
- Nie lamiemy istniejacych testow — NIGDY

## Look & Feel

N/A — Autosweep jest narzedziem CLI, brak frontendu. Interakcja odbywa sie przez terminal:
kolorowy output (sukces/porazka/revert), progress spinner, markdown raport jako plik wyjsciowy.

## Mini Threat Model

| Zagrozenie | Wektor ataku | Mitigacja |
|------------|-------------|-----------|
| **Subprocess injection** | Zlosliwy repo path lub nazwy plikow z shell metacharacters | `shell=False` we wszystkich subprocess calls, lista argumentow zamiast stringa |
| **API key leakage** | Hardcoded key, logowanie key w debug, wyciek do raportu | Klucz TYLKO z env var, nigdy w logach/raportach, `.gitignore` na `.env` |
| **Path traversal** | `--repo ../../etc` lub symlinki prowadzace poza repo | Resolve + walidacja sciezki, sprawdz czy jest git repo |
| **LLM prompt injection** | Zlosliwy kod w repo zawiera instrukcje dla LLM | Structured output (JSON mode), walidacja odpowiedzi LLM, nie wykonuj arbitrary code |
| **Dependency confusion** | Auto-install narzedzi z niezaufanych zrodel | Instalacja tylko znanych pakietow (ruff, mypy, etc.), weryfikacja nazw |
| **Niekontrolowane zmiany** | Autosweep modyfikuje krytyczne pliki | Operacje tylko na branchu, nigdy na master, nigdy push, revert na regression |

## Inspiracja

[karpathy/autoresearch](https://github.com/karpathy/autoresearch) — autonomiczna petla
badawcza dla treningu LLM. Autosweep adaptuje ten sam wzorzec (modify → measure → keep/revert)
z ML research na ogolne programowanie.
