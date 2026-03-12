# Contributing

## Development setup

```bash
git clone <repo-url>
cd autosweep
python -m venv .venv
source .venv/bin/activate
pip install -e ".[exploit]"
playwright install chromium   # Only needed for exploit testing
```

Install development tools:

```bash
pip install ruff mypy pytest
```

## Running tests

```bash
# All unit tests (fast, no Docker required)
pytest

# Skip integration tests explicitly
pytest -m "not integration"

# Run integration tests (requires Docker + ddev)
pytest -m integration
```

The test suite uses mocks for LLM calls, web search, and subprocess commands. Unit tests should not require network access, Docker, or API keys.

## Coding standards

### Style

- **Formatter/linter**: ruff (`ruff check .`, `ruff format .`)
- **Type checker**: mypy with strict mode
- **Line length**: 100 characters
- **Target Python**: 3.10+
- **Type hints**: required on all public function signatures
- **Docstrings**: on public interfaces only. Don't add docstrings to private methods or obvious functions.

### Patterns

- **ABC for extension points**: `LanguagePlugin`, `LLMProvider`, `SearchProvider`, `ExploitTest`, `Environment`
- **Dataclasses for data**: `MetricSnapshot`, `ExperimentRecord`, `Fix`, `Suggestion`, `ExploitResult`
- **`shell=False`**: all subprocess calls use explicit argument lists
- **No hardcoded secrets**: API keys come from environment variables only

### What to avoid

- Don't add features beyond the scope of your change
- Don't refactor code you're not directly modifying
- Don't add error handling for impossible scenarios
- Don't add backwards-compatibility shims — just change the code

## Testing guidelines

- Mock external dependencies (LLM, web search, subprocess, filesystem where needed)
- Use `@pytest.mark.integration` for tests that require Docker, ddev, or network access
- Test both success and failure paths
- Don't test implementation details — test behavior

Example test structure:

```python
def test_is_improvement_when_metric_decreases():
    baseline = MetricSnapshot(values={"errors": 5})
    candidate = MetricSnapshot(values={"errors": 3})
    assert is_improvement(baseline, candidate)

def test_is_improvement_rejects_regression():
    baseline = MetricSnapshot(values={"errors": 5, "warnings": 2})
    candidate = MetricSnapshot(values={"errors": 3, "warnings": 3})
    assert not is_improvement(baseline, candidate)
```

## Extension points

### Adding a language plugin

1. Create `src/autosweep/languages/your_language.py`
2. Subclass `LanguagePlugin` from `languages/base.py`
3. Implement: `name`, `detect()`, `get_tools()`, `install_tools()`, `run_tests()`, `run_scanners()`
4. Register in `detector.py`: add to `get_all_plugins()`
5. Add tests in `tests/languages/`

Reference implementation: `python.py` (simplest), `php.py` (with exploit integration).

### Adding an exploit test type

1. Create a new class in `src/autosweep/exploit/tests.py`
2. Subclass `ExploitTest`
3. Set `category` and `description` class attributes
4. Implement `run(base_url, browser) -> ExploitResult`
5. Add to `generator.py`'s `spec_to_test()` if it should be LLM-generatable
6. Add tests in `tests/exploit/`

Reference implementations: `AccessBypassTest` (simplest), `StoredXSSExploitTest` (most complex).

### Adding an LLM provider

1. Create `src/autosweep/llm/your_provider.py`
2. Subclass `LLMProvider` from `llm/base.py`
3. Implement: `analyze_issues()`, `generate_fix()`, `generate_exploit_hypothesis()`
4. Wire into `cli.py` or use programmatically

Reference implementations: `claude_api.py` (API-based), `claude_code.py` (CLI subprocess).

### Adding a framework environment

1. Create `src/autosweep/exploit/your_framework.py`
2. Subclass `Environment` from `exploit/environment.py`
3. Implement all abstract methods:
   - `is_available()` — check if runtime tooling is installed (e.g. `docker-compose version`)
   - `ensure_running()` — start the app, install dependencies, return `True` when ready
   - `reload()` — clear caches after code changes (e.g. `drush cr`, `python manage.py collectstatic`)
   - `get_base_url()` — return the app's base URL
   - `teardown()` — stop containers, clean up temp files
   - `framework` property — return framework name (e.g. `"django"`)
   - `module_name` property — return the module/package name under test
4. Override `login_path`, `login_username_field`, `login_password_field` if the framework uses different login form conventions (defaults are Drupal's `/user/login` with `name`/`pass` fields)
5. Add a detection predicate to `environment.py` and call `register_environment(your_detector, YourEnvironment)` in `_register_builtins()`
6. Add framework exploit configs in `configs.py` via `get_yourframework_common_exploits()`
7. Add tests in `tests/exploit/`

Reference: `ddev.py` (Drupal/ddev) is the canonical example.

### Adding a search provider

1. Create `src/autosweep/search/your_provider.py`
2. Subclass `SearchProvider` from `search/base.py`
3. Implement: `search()`, `fetch_url()`
4. Pass as `search_provider` in `LoopConfig`

Reference implementation: `websearch.py`.

## Commit conventions

Prefix commit messages with a type tag:

| Prefix | Usage |
|--------|-------|
| `feat:` | New feature |
| `fix:` | Bug fix |
| `test:` | Test additions or changes |
| `docs:` | Documentation |
| `security:` | Security fix or improvement |
| `refactor:` | Code restructuring without behavior change |

Example: `feat: add WordPress language plugin with wp-cli integration`

## Security policy

- All subprocess calls must use `shell=False` with explicit argument lists
- No hardcoded API keys, passwords, or secrets in source code
- Path validation: file operations must be restricted to the target repository
- Web search queries must be sanitized via `sanitize_query()` before sending
- SSRF prevention: block requests to localhost, private IPs, and link-local addresses
- Adversarial test generation: validate generated code via `_is_exploit_test_safe()` before execution
- Report security vulnerabilities privately — do not open public issues for security bugs
