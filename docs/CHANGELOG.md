# Changelog

## [0.1.0] - Unreleased

### Added
- Project skeleton with pyproject.toml
- Core autoresearch loop (modify → test → measure → keep/revert)
- Multi-metric tracking and comparison
- Git operations (branch, commit, revert)
- Python language plugin (ruff, mypy, bandit, radon, pytest)
- PHP language plugin (phpstan, php-cs-fixer, composer audit, phpunit)
- Language auto-detection (Python, PHP)
- Quality sweep mode
- Security sweep mode — known patterns (Phase A) + adversarial discovery (Phase B)
- 10 attack categories for adversarial testing
- Exploit test safety validation (_is_exploit_test_safe)
- SecurityReport with findings, hypotheses stats, regression tests
- Combined sweep mode (quality + security, 60/40 split)
- Markdown report generation with security section
- Web search via HttpxSearchProvider (DuckDuckGo API + httpx fallback)
- SSRF prevention — blocks internal IPs, AWS metadata, file:// URLs
- Search query sanitization — strips source code and secrets
- In-memory search cache with sensitive data protection
- CVE lookup — extract deps from requirements.txt / composer.lock, search for CVEs
- CVEReport with markdown output
- CLI with `quality`, `security`, `sweep` subcommands
- Web search fallback — when LLM can't generate fix, searches web for solution and retries
- Source URL in commit messages — when web research contributed to a fix
- Claude Code skill (`/autosweep`) with installation check, language detection, and report presentation
- Skill security rules: blocks root path, no auto-push, local-only install
