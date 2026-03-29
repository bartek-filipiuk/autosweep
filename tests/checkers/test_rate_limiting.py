"""Tests for checkers/rate_limiting.py."""

from __future__ import annotations

from pathlib import Path

from autosweep.checkers.rate_limiting import RateLimitingChecker


def _make_checker() -> RateLimitingChecker:
    return RateLimitingChecker()


def test_no_rate_limit_library_in_deps(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\ngunicorn\n")
    checker = _make_checker()
    findings = checker.check(tmp_path, {"requirements.txt": "django==4.2\ngunicorn\n"})
    descriptions = [f.description for f in findings]
    assert any("No rate-limiting library" in d for d in descriptions)


def test_rate_limit_library_present(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\ndjango-ratelimit\n")
    checker = _make_checker()
    files = {"requirements.txt": "django==4.2\ndjango-ratelimit\n", "app.py": "print('hello')"}
    findings = checker.check(tmp_path, files)
    descriptions = [f.description for f in findings]
    assert not any("No rate-limiting library" in d for d in descriptions)


def test_auth_endpoint_without_rate_limiting(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\n")
    checker = _make_checker()
    views_content = (
        "from django.urls import path\n"
        "path('login/', login_view, name='login')\n"
    )
    files = {
        "requirements.txt": "django==4.2\n",
        "urls.py": views_content,
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert len(auth_findings) >= 1


def test_auth_endpoint_with_rate_limiting(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\ndjango-ratelimit\n")
    checker = _make_checker()
    views_content = (
        "from django.urls import path\n"
        "from django_ratelimit.decorators import ratelimit\n"
        "\n"
        "@ratelimit(key='ip', rate='5/m')\n"
        "def login_view(request):\n"
        "    pass\n"
        "\n"
        "path('login/', login_view, name='login')\n"
    )
    files = {
        "requirements.txt": "django==4.2\ndjango-ratelimit\n",
        "urls.py": views_content,
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert len(auth_findings) == 0


def test_no_auth_endpoints_no_findings(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\n")
    checker = _make_checker()
    files = {
        "requirements.txt": "django==4.2\n",
        "views.py": "def index(request):\n    return HttpResponse('hello')\n",
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert len(auth_findings) == 0


def test_multiple_auth_patterns_detected(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\n")
    checker = _make_checker()
    urls_content = (
        "from django.urls import path\n"
        "path('login/', login_view, name='login')\n"
        "path('register/', register_view, name='register')\n"
        "path('password-reset/', reset_view, name='password-reset')\n"
    )
    files = {
        "requirements.txt": "django==4.2\n",
        "urls.py": urls_content,
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert len(auth_findings) >= 3


def test_fastapi_auth_endpoint_without_rate_limiting(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("fastapi\nuvicorn\n")
    checker = _make_checker()
    content = (
        "from fastapi import FastAPI\n"
        "app = FastAPI()\n"
        "@app.post('/login')\n"
        "async def login():\n"
        "    pass\n"
    )
    files = {
        "requirements.txt": "fastapi\nuvicorn\n",
        "main.py": content,
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert len(auth_findings) >= 1


def test_auth_endpoint_severity_high_without_library(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\n")
    checker = _make_checker()
    urls_content = "path('login/', login_view, name='login')\n"
    files = {
        "requirements.txt": "django==4.2\n",
        "urls.py": urls_content,
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert all(f.severity == "HIGH" for f in auth_findings)


def test_auth_endpoint_severity_medium_with_library(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\ndjango-ratelimit\n")
    checker = _make_checker()
    urls_content = "path('login/', login_view, name='login')\n"
    files = {
        "requirements.txt": "django==4.2\ndjango-ratelimit\n",
        "urls.py": urls_content,
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert all(f.severity == "MEDIUM" for f in auth_findings)


def test_non_python_files_skipped(tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("django==4.2\n")
    checker = _make_checker()
    files = {
        "requirements.txt": "django==4.2\n",
        "urls.js": "path('login/', login_view)",
    }
    findings = checker.check(tmp_path, files)
    auth_findings = [f for f in findings if "Auth endpoint" in f.description]
    assert len(auth_findings) == 0


def test_deps_from_source_files_dict(tmp_path: Path):
    # No file on disk, but present in source_files dict
    checker = _make_checker()
    files = {"requirements.txt": "django==4.2\n"}
    findings = checker.check(tmp_path, files)
    descriptions = [f.description for f in findings]
    assert any("No rate-limiting library" in d for d in descriptions)


def test_no_deps_file_returns_no_dep_findings(tmp_path: Path):
    checker = _make_checker()
    files = {"app.py": "print('hello')"}
    findings = checker.check(tmp_path, files)
    dep_findings = [f for f in findings if "No rate-limiting library" in f.description]
    assert len(dep_findings) == 0


# --- Checker metadata ---


def test_checker_name():
    checker = _make_checker()
    assert checker.name == "rate_limiting"


def test_checker_categories():
    checker = _make_checker()
    assert checker.categories == ["rate-limit"]


def test_checker_cannot_auto_fix():
    checker = _make_checker()
    assert checker.can_auto_fix() is False
