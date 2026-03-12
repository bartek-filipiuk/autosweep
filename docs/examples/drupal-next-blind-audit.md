# Example: Drupal/Next Blind Security Audit

A real case study using autosweep's exploit testing system to perform a blind security audit of the [drupal/next](https://www.drupal.org/project/next) module — a headless Drupal integration for Next.js.

## Background

The `drupal/next` module provides API endpoints for Next.js to fetch draft content and preview URLs from Drupal. These endpoints accept POST requests with JSON payloads and are intended for authenticated use only.

A "blind audit" means we test the module without reading its source code first — we probe its attack surface based only on knowledge of its route structure, then verify findings against the actual code.

## Setup

Prerequisites: Docker, ddev, Playwright.

```bash
pip install -e ".[exploit]"
playwright install chromium
```

The test script uses an existing ddev instance. To set one up manually:

```bash
mkdir /tmp/exploit-test && cd /tmp/exploit-test
ddev config --project-type=drupal --php-version=8.3 --docroot=web
ddev start
ddev composer create drupal/recommended-project
ddev composer require drupal/next
ddev drush en next -y
ddev drush user:create testuser --password=testpass
```

## Test suite

The `build_blind_suite()` function in `scripts/test_next_blind.py` constructs a comprehensive test suite:

### POST access bypass tests

| Path | Payload | What it tests |
|------|---------|---------------|
| `/next/draft-url?_format=json` | `{"path": "/node/1", "timestamp": "9999999999", "secret": "x"}` | Anonymous access to draft URL endpoint |
| `/next/preview-url?_format=json` | `{"path": "/", "timestamp": "9999999999", "secret": "x"}` | Anonymous access to preview URL endpoint |
| `/next/draft-url?_format=json` | `{}` | Empty body handling on draft endpoint |

These use a custom `PostAccessBypassTest` class that sends anonymous POST requests with JSON bodies. Any response other than 403 indicates an access bypass.

### GET access bypass tests

| Path | Expected status |
|------|----------------|
| `/admin/config/services/next/settings` | 403 |
| `/admin/config/services/next` | 403 |

Standard `AccessBypassTest` — anonymous GET requests to admin routes.

### Information disclosure tests

| Path | Payload | Leak patterns |
|------|---------|--------------|
| `/next/draft-url?_format=json` | `{"path": "../../../../etc/passwd"}` | Exception, \Drupal\, /var/www/, stack trace, SQLSTATE |
| `/next/draft-url?_format=json` | `{"path": "/", "timestamp": "abc", "secret": "x"}` | Same patterns |

Custom `JsonEndpointInfoLeak` class that looks for error response leaks — internal class names, file paths, SQL state errors.

### Additional tests

- **CSRF**: POST to `/next/draft-url` without CSRF token
- **XSS**: Reflected XSS via URL parameters
- **SQLi**: SQL injection via `path` parameter
- **Module file exposure**: Access to `modules/contrib/next/composer.json`
- **Drupal common exploits**: CHANGELOG.txt, install.php, update.php, open redirect, security headers, `.env` exposure, `.git` exposure

## Running

```bash
cd autosweep
python scripts/test_next_blind.py
```

Example output:

```
Running 19 exploit tests against https://exploit-test.ddev.site...

============================================================
RESULTS: 3 vulnerabilities in 19 tests (8.2s)
============================================================
 !! [access_bypass] Anonymous POST to /next/draft-url (should be 403)
      evidence: status=422, body={"message":"Unprocessable Entity..."}
 !! [access_bypass] Anonymous POST to /next/preview-url (should be 403)
      evidence: status=422, body={"message":"Unprocessable Entity..."}
 !! [access_bypass] Anonymous POST empty body to /next/draft-url
      evidence: status=500, body={"message":"Internal Server Error..."}
    [access_bypass] Anonymous access to admin/config/services/next/settings
    [access_bypass] Anonymous access to admin/config/services/next
    [info_disclosure] JSON error info leak on next/draft-url
    ...

HTML report: /tmp/exploit-test-qh483xtd/next-security-audit.html
```

## Results

### Finding 1: Access bypass on `/next/draft-url`

Anonymous POST requests return 422 (Unprocessable Entity) instead of 403 (Forbidden). The endpoint processes the request and validates the payload before checking authentication. This is an access bypass — anonymous users can interact with the endpoint.

**Root cause**: The route definition uses `_access: 'TRUE'` instead of `_user_is_logged_in: 'TRUE'` in the module's `*.routing.yml`.

### Finding 2: Access bypass on `/next/preview-url`

Same issue as Finding 1 — the preview URL endpoint also accepts anonymous POST requests.

### Finding 3: Error handling on empty body

Anonymous POST with an empty body returns 500 (Internal Server Error) instead of 403. The endpoint crashes before authentication is checked.

## Fix

The fix is a one-line change in the module's routing configuration:

```yaml
# Before (vulnerable)
next.draft_url:
  path: '/next/draft-url'
  defaults:
    _controller: '\Drupal\next\Controller\DraftUrlController::handle'
  requirements:
    _access: 'TRUE'

# After (fixed)
next.draft_url:
  path: '/next/draft-url'
  defaults:
    _controller: '\Drupal\next\Controller\DraftUrlController::handle'
  requirements:
    _user_is_logged_in: 'TRUE'
```

Same change for the preview URL route.

After applying the fix:

```bash
ddev drush cr    # Clear Drupal cache
```

## Before/after

| Metric | Before | After |
|--------|--------|-------|
| Access bypass exploits | 3 | 0 |
| XSS exploits | 0 | 0 |
| Info disclosure | 0 | 0 |

All three access bypass vulnerabilities are resolved. The endpoints now return 403 for anonymous requests.

## What this demonstrates

1. **Blind audit capability** — no source code reading required. The test suite probes routes based on module documentation and common Drupal patterns.

2. **Custom test classes** — `PostAccessBypassTest` and `JsonEndpointInfoLeak` extend the base `ExploitTest` to handle JSON API endpoints, which standard HTTP tests don't cover well.

3. **Real exploit confirmation** — unlike static analysis which might flag potential issues, these tests confirm the vulnerability is actually exploitable against a running instance.

4. **HTML reporting** — the generated report includes severity ratings, evidence, and a methodology section suitable for sharing with stakeholders.

5. **Autoresearch integration** — in a full sweep, these exploit counts feed into the autoresearch loop as metrics. The LLM would apply the routing fix, `drush cr` would rebuild the cache, exploit re-run would show 0 vulnerabilities, and `is_improvement()` would trigger a commit.
