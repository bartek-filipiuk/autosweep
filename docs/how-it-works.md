# How It Works

## Karpathy's autoresearch

Autosweep is built on the [autoresearch](https://github.com/karpathy/autoresearch) concept by Andrej Karpathy. The original idea: give an LLM a measurable target (ML training loss), let it propose changes, measure the result, and keep only improvements. Over many iterations, the system autonomously improves the target.

Autosweep adapts this to code quality and security. The measurable target is scanner output — linter errors, type errors, security vulnerabilities. The LLM proposes fixes, scanners measure the result, and only improvements are kept.

## The core loop

```
  ┌──────────────────────────────────────────────────────────────┐
  │                                                              │
  │   1. BASELINE          Run scanners, establish metrics       │
  │        │                                                     │
  │        ▼                                                     │
  │   2. ANALYZE           LLM reads code + metrics,             │
  │        │               picks highest-impact issue             │
  │        ▼                                                     │
  │   3. DEGENERATION      Skip if (file, issue) was             │
  │      GUARD             already rejected                      │
  │        │                                                     │
  │        ▼                                                     │
  │   4. GENERATE FIX      LLM produces exact code               │
  │        │               replacement                           │
  │        ▼                                                     │
  │   5. WEB SEARCH        If fix is empty, search web           │
  │      (fallback)        for solutions, re-generate            │
  │        │                                                     │
  │        ▼                                                     │
  │   6. APPLY + TEST      String replace in file,               │
  │        │               run test suite                        │
  │        ▼                                                     │
  │   7. MEASURE           Run scanners again,                   │
  │        │               get new metrics                       │
  │        ▼                                                     │
  │   8. COMPARE ──── better ──► COMMIT (atomic)                 │
  │        │                        │                            │
  │        └── worse ──► REVERT     └──► loop back to step 2    │
  │                                                              │
  └──────────────────────────────────────────────────────────────┘
```

### Step-by-step

**1. Baseline.** Autosweep runs all configured scanners (e.g., ruff + mypy + bandit for Python) and collects a `MetricSnapshot` — a dictionary of metric names to integer counts. Example: `{"ruff_errors": 15, "mypy_errors": 3, "bandit_high": 1}`.

**2. Analyze.** The LLM receives the full source code and current metrics. It returns a `Suggestion`: which file to fix, what issue to address, and why this issue has the highest impact.

**3. Degeneration guard.** The loop tracks every rejected `(file, issue)` pair. If the LLM suggests the same fix that was already rejected, it's skipped immediately. This prevents the loop from wasting budget on repeated bad suggestions.

**4. Generate fix.** The LLM receives the specific file content and issue description. It returns a `Fix`: the exact `original` string to find in the file and its `replacement`. The fix must be a precise string match — no fuzzy patching.

**5. Web search fallback.** If the LLM returns an empty fix (it doesn't know how to fix the issue), autosweep optionally queries a web search provider (DuckDuckGo) with a sanitized query. The search results are fed back to the LLM for a second attempt. If the fix came from a web source, the source URL is included in the commit message.

**6. Apply + test.** The fix is applied via exact string replacement. Then the test suite runs. If tests fail, the fix is immediately reverted — the hard test gate is non-negotiable.

**7. Measure.** Scanners run again to produce a new `MetricSnapshot`.

**8. Compare.** The `is_improvement()` function decides:
- At least one metric must decrease (improve)
- No metric may increase (regress)
- Only metrics present in both snapshots are compared

If it's an improvement, the changed file is committed atomically. If not, the file is reverted to its pre-fix state.

The loop repeats from step 2 until the budget is exhausted or all metrics reach zero.

## Metric system

### MetricSnapshot

A `MetricSnapshot` is a dictionary mapping metric names to integer counts. Lower is always better — zero means no issues.

```python
{"ruff_errors": 15, "mypy_errors": 3, "bandit_high": 1}
```

Scanners produce these snapshots. Each language plugin defines which scanners run and what metrics they emit:

| Plugin | Metrics |
|--------|---------|
| Python | `ruff_errors`, `ruff_warnings`, `mypy_errors`, `bandit_high`, `bandit_medium`, `bandit_low` |
| PHP | `phpstan_errors`, `composer_audit_high`, `composer_audit_medium`, `composer_audit_low` |
| PHP (exploit) | Above + `xss_exploits`, `access_bypass_exploits`, `csrf_exploits`, etc. |

### MetricHistory

`MetricHistory` accumulates all `ExperimentRecord` entries during a sweep. Each record captures: the experiment ID, description, file changed, baseline metrics, result metrics, whether it was accepted, the reason, wall-clock duration, per-step timings, and whether web search was used.

### is_improvement()

The improvement rule is strict:

```
is_improvement(baseline, candidate) →
  at least one metric decreased AND no metric increased
```

This zero-regression policy means autosweep never trades one problem for another. If fixing a ruff error introduces a mypy error, the fix is reverted.

## Safety mechanisms

### Hard test gate

Every fix must pass the full test suite. If tests fail, the fix is reverted — no exceptions, no overrides. This is the primary safety mechanism preventing autosweep from breaking working code.

### Degeneration guard

The loop tracks rejected `(file, issue)` pairs in `_rejected_pairs`. If the LLM suggests the same fix again, it's skipped without spending an API call on fix generation. This prevents the budget from being wasted on repeated failures.

### Circuit breaker

If `max_consecutive_errors` (default: 3) experiments in a row fail with errors (not just rejections, but actual crashes or exceptions), the loop stops early. This prevents runaway API costs when something is fundamentally broken.

### Branch isolation

All changes happen on a dedicated branch (`autosweep/{mode}-YYYY-MM-DD`). The main/master branch is never modified. Every accepted fix is an atomic commit — one file, one issue, one commit.

### Zero-regression policy

The `is_improvement()` function enforces that no metric may increase. Even if a fix reduces 10 errors but introduces 1 new error in a different metric, it's rejected.

## Security mode

Security sweeps have two phases:

### Phase A: known patterns

Same autoresearch loop as quality mode, but targeting security scanner output. For PHP projects, this includes `composer_audit_high/medium/low` from `composer audit` and exploit test results from the Playwright-based system.

### Phase B: adversarial discovery

Claude acts as a penetration tester. For each of 10 attack categories, it:

1. Analyzes the source code for that category of vulnerability
2. Generates a hypothesis about a specific vulnerability
3. Writes an exploit test (a pytest file)
4. Runs the test — if it passes, the vulnerability is confirmed
5. Commits the test as a regression test

The 10 attack categories:

| Category | Description |
|----------|-------------|
| injection | SQL injection, OS command injection, code injection |
| auth_bypass | Authentication bypass, broken access control, privilege escalation |
| path_traversal | Path traversal, directory traversal, file inclusion |
| xss | Cross-site scripting — reflected, stored, DOM-based |
| ssrf | Server-side request forgery |
| race_condition | TOCTOU bugs, concurrent state corruption |
| deserialization | Insecure deserialization |
| crypto | Weak cryptography, hardcoded keys, weak randomness |
| info_leak | Information disclosure, stack traces, debug endpoints |
| mass_assignment | Mass assignment — unfiltered request binding |

Adversarial tests are safety-checked before execution. Tests containing dangerous operations (`os.remove`, `shutil.rmtree`, `os.system`, `subprocess.call`, SQL drops) are blocked.

## Web search fallback

When the LLM can't generate a fix directly, autosweep can search the web for solutions:

1. The query is sanitized — code snippets, file paths, and sensitive patterns (API keys, passwords) are stripped
2. SSRF prevention blocks requests to localhost, private IPs, and link-local addresses
3. DuckDuckGo returns results
4. The LLM uses search results to generate an informed fix
5. If a fix comes from web search, the source URL is recorded in the commit message

## What autoresearch is NOT

- **Not a PR bot.** Autosweep does not create pull requests, comment on issues, or push to remote repositories. It creates a local branch with commits.
- **Not a feature builder.** It fixes existing issues found by scanners. It does not add features, refactor architecture, or write new code beyond targeted fixes.
- **Not a replacement for code review.** Review the autosweep branch before merging. The tool aims for safe, minimal changes, but human review is still essential.
- **Not deterministic.** LLM outputs vary between runs. The same codebase may get different fixes on different runs.
