# Architecture

Technical reference for contributors. Covers project structure, module dependencies, key interfaces, and data flow.

## Project structure

```
autosweep/
├── pyproject.toml                      # Project metadata, entry points, dependencies
├── README.md                           # GitHub landing page
├── docs/                               # Documentation
│   ├── README.md                       # Docs hub / index
│   ├── getting-started.md              # Onboarding guide
│   ├── how-it-works.md                 # Methodology deep dive
│   ├── cli-reference.md               # CLI flags and options
│   ├── exploit-testing.md             # Playwright exploit system
│   ├── reports.md                      # Report formats
│   ├── architecture.md                 # This file
│   ├── CONTRIBUTING.md                 # Contributor guide
│   └── examples/
│       └── drupal-next-blind-audit.md  # Case study
├── src/autosweep/
│   ├── __init__.py
│   ├── cli.py                          # Click CLI: quality, security, sweep commands
│   ├── core/
│   │   ├── loop.py                     # AutoresearchLoop + LoopConfig
│   │   ├── metrics.py                  # MetricSnapshot, ExperimentRecord, MetricHistory
│   │   ├── reporter.py                 # Markdown report generation
│   │   ├── experiment_log.py           # JSONL append-only logging
│   │   └── git.py                      # Branch creation, atomic commits, revert
│   ├── languages/
│   │   ├── base.py                     # LanguagePlugin ABC, Tool, RunResult
│   │   ├── detector.py                 # Auto-detection: get_all_plugins(), detect_languages()
│   │   ├── python.py                   # PythonPlugin: ruff, mypy, bandit, pytest
│   │   └── php.py                      # PHPPlugin: phpstan, composer audit, phpunit, exploits
│   ├── llm/
│   │   ├── base.py                     # LLMProvider ABC, Suggestion, Fix, LLMError
│   │   ├── claude_api.py              # ClaudeAPIProvider: Anthropic SDK, retry logic
│   │   └── claude_code.py             # ClaudeCodeProvider: claude -p subprocess
│   ├── modes/
│   │   ├── quality.py                  # run_quality_sweep(): scanner-driven loop
│   │   └── security.py                 # run_security_sweep(): Phase A + Phase B adversarial
│   ├── exploit/
│   │   ├── environment.py             # Environment ABC + registry + framework detectors
│   │   ├── tests.py                    # ExploitTest ABC + 9 concrete test classes
│   │   ├── suite.py                    # ExploitSuite: run tests, collect results
│   │   ├── runner.py                   # ExploitRunner: environment + browser orchestration
│   │   ├── configs.py                  # Hardcoded exploit configs per module/framework
│   │   ├── generator.py               # ExploitSpec: LLM-generated test specs
│   │   ├── ddev.py                     # DdevEnvironment(Environment): Drupal via ddev
│   │   └── report.py                   # HTML report generation with embedded CSS
│   ├── search/
│   │   ├── base.py                     # SearchProvider ABC, SearchResult
│   │   └── websearch.py               # HttpxSearchProvider: DuckDuckGo, SSRF prevention
│   ├── ui/
│   │   └── console.py                  # SweepConsole: Rich terminal output
│   └── skill/
│       └── SKILL.md                    # Claude Code skill definition
├── scripts/
│   ├── test_next_blind.py              # Blind audit: drupal/next module
│   ├── test_exploits_live.py           # Live exploit testing
│   ├── test_disable_login.py           # Disable login module test
│   ├── run_exploits_now.py             # Quick manual exploit run
│   └── validate_drupal_cve.py          # CVE validation
└── tests/                              # pytest test suite (mirrors src/ structure)
    ├── core/
    ├── exploit/
    ├── languages/
    ├── llm/
    ├── modes/
    ├── search/
    ├── skill/
    └── ui/
```

## Module dependency diagram

```
                        ┌─────────┐
                        │  cli.py │
                        └────┬────┘
                             │
                    ┌────────┴────────┐
                    ▼                 ▼
              ┌──────────┐    ┌────────────┐
              │  modes/  │    │ languages/ │
              │ quality  │    │  detector  │
              │ security │    └─────┬──────┘
              └────┬─────┘          │
                   │          ┌─────┴──────┐
                   │          ▼            ▼
                   │    ┌──────────┐ ┌──────────┐
                   │    │  python  │ │   php    │
                   │    └──────────┘ └────┬─────┘
                   │                      │
                   ▼                      ▼
              ┌──────────┐         ┌──────────────┐
              │  core/   │         │   exploit/   │
              │  loop    │         │  environment │
              │  metrics │         │  runner      │
              │  git     │         │  suite       │
              │  reporter│         │  tests       │
              │  exp_log │         │  ddev        │
              └────┬─────┘         │  configs     │
                   │               │  generator   │
                   ▼               │  report      │
                                   └──────────────┘
              ┌──────────┐
              │   llm/   │
              │ claude_api│
              │ claude_code│
              └────┬─────┘
                   │
                   ▼
              ┌──────────┐
              │ search/  │
              │ websearch│
              └──────────┘
```

Dependency direction: upper modules depend on lower modules, never the reverse. `core/loop.py` depends on `LanguagePlugin` and `LLMProvider` abstractions, not concrete implementations.

## Key interfaces

### LanguagePlugin (ABC)

Defined in `languages/base.py`. Represents a language-specific scanner and test integration.

```python
class LanguagePlugin(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def detect(self, path: Path) -> bool: ...

    @abstractmethod
    def get_tools(self) -> list[Tool]: ...

    @abstractmethod
    def install_tools(self, path: Path) -> None: ...

    @abstractmethod
    def run_tests(self, path: Path) -> RunResult: ...

    @abstractmethod
    def run_scanners(self, path: Path) -> MetricSnapshot: ...
```

Implementations: `PythonPlugin`, `PHPPlugin`.

Supporting dataclasses:

- `Tool(name: str, command: list[str], install_command: list[str] | None)`
- `RunResult(passed: bool, total: int, failed: int, errors: int, output: str)`

### LLMProvider (ABC)

Defined in `llm/base.py`. Represents an LLM backend for analysis and fix generation.

```python
class LLMProvider(ABC):
    @abstractmethod
    def analyze_issues(self, files: dict[str, str], metrics: MetricSnapshot,
                       history: list[str]) -> Suggestion: ...

    @abstractmethod
    def generate_fix(self, file_path: str, file_content: str,
                     issue: str, context: str) -> Fix: ...

    def generate_exploit_hypothesis(self, files: dict[str, str], category: str,
                                     category_description: str,
                                     past_hypotheses: list[str]) -> dict[str, str] | None:
        return None  # Optional — concrete method with default
```

Implementations: `ClaudeAPIProvider`, `ClaudeCodeProvider`.

Supporting dataclasses:

- `Suggestion(file: str, issue: str, reasoning: str, priority: int)`
- `Fix(file: str, original: str, replacement: str, reasoning: str)`

### SearchProvider (ABC)

Defined in `search/base.py`. Web search integration for the fallback mechanism.

```python
class SearchProvider(ABC):
    @abstractmethod
    def search(self, query: str) -> list[SearchResult]: ...

    @abstractmethod
    def fetch_url(self, url: str) -> str: ...
```

Implementation: `HttpxSearchProvider`.

Supporting dataclass: `SearchResult(title: str, url: str, snippet: str)`.

### Environment (ABC)

Defined in `exploit/environment.py`. Framework-agnostic interface for managing a live application instance during exploit testing.

```python
class Environment(ABC):
    @classmethod
    @abstractmethod
    def is_available(cls) -> bool: ...

    @abstractmethod
    def ensure_running(self) -> bool: ...

    @abstractmethod
    def reload(self) -> None: ...

    @abstractmethod
    def get_base_url(self) -> str: ...

    @abstractmethod
    def teardown(self) -> None: ...

    @property
    @abstractmethod
    def framework(self) -> str: ...

    @property
    @abstractmethod
    def module_name(self) -> str: ...

    # Concrete defaults (overridable)
    @property
    def login_path(self) -> str: return "/user/login"
    @property
    def login_username_field(self) -> str: return "name"
    @property
    def login_password_field(self) -> str: return "pass"
```

Implementation: `DdevEnvironment` (Drupal via ddev).

The module also provides:

- `detect_environment(path)` — auto-detect and instantiate the right Environment
- `register_environment(detector, env_class)` — register custom environments
- `get_source_extensions(framework)` — file globs for a framework's source files
- `FRAMEWORK_DETECTORS` — dict of detection predicates for known frameworks

### ExploitTest (ABC)

Defined in `exploit/tests.py`. Individual exploit test.

```python
class ExploitTest(ABC):
    category: str
    description: str

    @abstractmethod
    def run(self, base_url: str, browser: Browser) -> ExploitResult: ...
```

9 implementations: `XSSExploitTest`, `StoredXSSExploitTest`, `AccessBypassTest`, `CSRFExploitTest`, `SQLInjectionTest`, `OpenRedirectTest`, `SSTITest`, `InfoDisclosureTest`, `HeaderSecurityTest`.

Supporting dataclass: `ExploitResult(exploited: bool, category: str, description: str, evidence: str)`.

## Data flow: quality sweep

Complete trace from CLI invocation to report generation.

```
autosweep quality --repo /project --budget 10
│
├── cli.py: parse args, instantiate ClaudeAPIProvider("claude-sonnet-4-20250514")
├── detector.py: detect_languages(/project) → [PythonPlugin()]
├── quality.py: run_quality_sweep(repo, plugin, llm, budget=10)
│   ├── git.py: is_git_repo() → True
│   ├── plugin.install_tools() → pip install ruff mypy bandit
│   ├── git.py: create_branch() → "autosweep/quality-2026-03-12"
│   ├── plugin.run_scanners() → MetricSnapshot({"ruff_errors": 15, ...})
│   ├── experiment_log.py: write_session_header()
│   │
│   ├── loop.py: AutoresearchLoop(config, plugin, llm).run()
│   │   ├── Iteration 1:
│   │   │   ├── llm.analyze_issues(files, metrics, history) → Suggestion
│   │   │   ├── _rejected_pairs check → not seen before
│   │   │   ├── llm.generate_fix(file, content, issue) → Fix
│   │   │   ├── apply fix: string replace in file
│   │   │   ├── plugin.run_tests() → RunResult(passed=True)
│   │   │   ├── plugin.run_scanners() → MetricSnapshot({"ruff_errors": 14, ...})
│   │   │   ├── is_improvement(baseline, candidate) → True
│   │   │   ├── git.py: atomic_commit(file, message)
│   │   │   └── ExperimentRecord(accepted=True, reason="improvement")
│   │   ├── Iteration 2..N: same cycle
│   │   └── Return MetricHistory
│   │
│   ├── experiment_log.py: write_session_end()
│   ├── reporter.py: generate_report() → markdown string
│   ├── reporter.py: save_report() → /project/autosweep-report-2026-03-12.md
│   └── Return (history, report_path)
│
├── cli.py: print summary, exit code 0
```

## Key data types

| Type | Module | Description |
|------|--------|-------------|
| `MetricSnapshot` | `core/metrics.py` | `dict[str, int]` wrapper — scanner output, lower is better |
| `ExperimentRecord` | `core/metrics.py` | One iteration: description, file, baseline, result, accepted, reason, timing |
| `MetricHistory` | `core/metrics.py` | Accumulates records, tracks current baseline |
| `LoopConfig` | `core/loop.py` | Loop parameters: repo, budget, verbose, commit_prefix, search_provider, max_consecutive_errors, experiment_log, on_experiment callback |
| `Suggestion` | `llm/base.py` | LLM analysis output: file, issue, reasoning, priority |
| `Fix` | `llm/base.py` | LLM fix output: file, original text, replacement text, reasoning |
| `Environment` | `exploit/environment.py` | ABC for framework-specific live app management |
| `EnvironmentDetector` | `exploit/environment.py` | `Callable[[Path], bool]` — predicate for framework detection |
| `ExploitResult` | `exploit/tests.py` | Single exploit test result: exploited, category, evidence |
| `ExploitRunResult` | `exploit/suite.py` | Suite execution result: counts dict, individual results |
| `ExploitSpec` | `exploit/generator.py` | LLM-generated exploit specification |
| `SecurityFinding` | `modes/security.py` | Finding with severity, category, file, status |
| `SecurityReport` | `modes/security.py` | Collected findings + adversarial stats |
| `RunResult` | `languages/base.py` | Test execution result: passed, total, failed, errors |
| `SearchResult` | `search/base.py` | Web search hit: title, url, snippet |

## LLM interaction

### System prompts

`ClaudeAPIProvider` uses two system prompts:

**Analysis/fix prompt** — instructs the LLM to respond with JSON containing file, issue, reasoning (for analysis) or file, original, replacement, reasoning (for fixes).

**Exploit hypothesis prompt** — instructs the LLM to analyze source code for a specific attack category and respond with a hypothesis, exploit test code, and target file.

Both providers parse LLM output as JSON, handling markdown code block wrappers (```json ... ```).

### Retry logic (API provider)

- 3 retries with delays: 1s, 2s, 4s
- Retries on: `RateLimitError`, `APIConnectionError`, `APITimeoutError`
- Fails immediately on: `AuthenticationError`

### Claude Code provider

Invokes `claude -p "{prompt}" --output-format json --model {model} --effort {effort}` as a subprocess. Timeout: 120s (180s when web search tools are enabled).

## Security design

### Shell command execution

All subprocess calls use `shell=False` with explicit argument lists. No shell interpretation of user input.

### Path validation

File operations are restricted to the target repository. The loop collects source files from known extensions only, skipping hidden directories, virtual environments, and dependency folders.

### Web search safety

- `sanitize_query()` strips code snippets, file paths, and sensitive patterns (API keys, passwords, secrets, certificates)
- `_is_safe_url()` blocks requests to: `localhost`, `127.0.0.1`, `169.254.169.254`, `10.x.x.x`, `172.16-31.x.x`, `192.168.x.x`
- `SearchCache` never caches queries flagged as sensitive

### Adversarial test safety

`_is_exploit_test_safe()` blocks generated tests containing: `os.remove`, `shutil.rmtree`, `os.system`, `subprocess.call`, file write operations, SQL drop statements. Allows these patterns only within assertion contexts.

### Git isolation

All changes happen on dedicated branches. `main` and `master` are in the `PROTECTED_BRANCHES` set. Atomic commits ensure each fix is independently revertable.
