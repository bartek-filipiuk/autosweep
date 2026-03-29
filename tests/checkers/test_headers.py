"""Tests for checkers/headers.py."""

from __future__ import annotations

from pathlib import Path

from autosweep.checkers.headers import (
    SecurityHeadersChecker,
    _detect_framework,
    _find_line,
    _has_false_setting,
)


def _make_checker() -> SecurityHeadersChecker:
    return SecurityHeadersChecker()


# --- Django tests ---


def test_django_missing_hsts():
    checker = _make_checker()
    files = {"myapp/settings.py": "DEBUG = False\nINSTALLED_APPS = ['django.contrib.admin']"}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("HSTS" in d for d in descriptions)


def test_django_wildcard_cors():
    checker = _make_checker()
    content = (
        "INSTALLED_APPS = ['django.contrib.admin']\n"
        "CORS_ALLOWED_ORIGINS = ['*']\n"
        "SECURE_HSTS_SECONDS = 31536000\n"
        "X_FRAME_OPTIONS = 'DENY'\n"
        "CSRF_COOKIE_SECURE = True\n"
        "SESSION_COOKIE_SECURE = True\n"
    )
    files = {"myapp/settings.py": content}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("CORS allows wildcard" in d for d in descriptions)


def test_django_cors_allow_all():
    checker = _make_checker()
    content = (
        "INSTALLED_APPS = ['django.contrib.admin']\n"
        "CORS_ALLOW_ALL_ORIGINS = True\n"
        "SECURE_HSTS_SECONDS = 31536000\n"
        "X_FRAME_OPTIONS = 'DENY'\n"
        "CSRF_COOKIE_SECURE = True\n"
        "SESSION_COOKIE_SECURE = True\n"
    )
    files = {"myapp/settings.py": content}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("CORS allows all origins" in d for d in descriptions)


def test_django_everything_configured():
    checker = _make_checker()
    content = (
        "INSTALLED_APPS = ['django.contrib.admin']\n"
        "SECURE_HSTS_SECONDS = 31536000\n"
        "X_FRAME_OPTIONS = 'DENY'\n"
        "CSRF_COOKIE_SECURE = True\n"
        "SESSION_COOKIE_SECURE = True\n"
    )
    files = {"myapp/settings.py": content}
    findings = checker.check(Path("/repo"), files)
    assert len(findings) == 0


def test_django_csrf_cookie_false():
    checker = _make_checker()
    content = (
        "INSTALLED_APPS = ['django.contrib.admin']\n"
        "SECURE_HSTS_SECONDS = 31536000\n"
        "X_FRAME_OPTIONS = 'DENY'\n"
        "CSRF_COOKIE_SECURE = False\n"
        "SESSION_COOKIE_SECURE = True\n"
    )
    files = {"myapp/settings.py": content}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("CSRF cookie not marked as secure" in d for d in descriptions)


def test_django_session_cookie_false():
    checker = _make_checker()
    content = (
        "INSTALLED_APPS = ['django.contrib.admin']\n"
        "SECURE_HSTS_SECONDS = 31536000\n"
        "X_FRAME_OPTIONS = 'DENY'\n"
        "CSRF_COOKIE_SECURE = True\n"
        "SESSION_COOKIE_SECURE = False\n"
    )
    files = {"myapp/settings.py": content}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("Session cookie not marked as secure" in d for d in descriptions)


# --- Flask tests ---


def test_flask_without_talisman():
    checker = _make_checker()
    files = {"app.py": "from flask import Flask\napp = Flask(__name__)"}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("Flask-Talisman" in d for d in descriptions)


def test_flask_with_talisman():
    checker = _make_checker()
    files = {"app.py": "from flask import Flask\nfrom flask_talisman import Talisman\napp = Flask(__name__)"}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert not any("Flask-Talisman" in d for d in descriptions)


def test_flask_wildcard_cors():
    checker = _make_checker()
    files = {"app.py": "from flask import Flask\napp = Flask(__name__)\nCORS(app, origins='*')"}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("Flask-CORS allows wildcard" in d for d in descriptions)


# --- FastAPI tests ---


def test_fastapi_wildcard_cors():
    checker = _make_checker()
    content = (
        "from fastapi import FastAPI\n"
        "from fastapi.middleware.cors import CORSMiddleware\n"
        "app = FastAPI()\n"
        "app.add_middleware(CORSMiddleware, allow_origins=['*'])\n"
    )
    files = {"main.py": content}
    findings = checker.check(Path("/repo"), files)
    descriptions = [f.description for f in findings]
    assert any("FastAPI CORS allows wildcard" in d for d in descriptions)


def test_fastapi_no_wildcard_cors():
    checker = _make_checker()
    content = (
        "from fastapi import FastAPI\n"
        "from fastapi.middleware.cors import CORSMiddleware\n"
        "app = FastAPI()\n"
        "app.add_middleware(CORSMiddleware, allow_origins=['https://example.com'])\n"
    )
    files = {"main.py": content}
    findings = checker.check(Path("/repo"), files)
    assert len(findings) == 0


# --- Unknown framework ---


def test_unknown_framework_no_findings():
    checker = _make_checker()
    files = {"main.py": "print('hello world')"}
    findings = checker.check(Path("/repo"), files)
    assert len(findings) == 0


# --- Helper function tests ---


def test_detect_framework_django():
    files = {"myapp/settings.py": "DEBUG = True"}
    assert _detect_framework(files) == "django"


def test_detect_framework_django_by_content():
    files = {"app.py": "import django"}
    assert _detect_framework(files) == "django"


def test_detect_framework_flask():
    files = {"app.py": "app = Flask(__name__)"}
    assert _detect_framework(files) == "flask"


def test_detect_framework_flask_by_import():
    files = {"app.py": "from flask import Flask"}
    assert _detect_framework(files) == "flask"


def test_detect_framework_fastapi():
    files = {"main.py": "app = FastAPI()"}
    assert _detect_framework(files) == "fastapi"


def test_detect_framework_fastapi_by_import():
    files = {"main.py": "from fastapi import FastAPI"}
    assert _detect_framework(files) == "fastapi"


def test_detect_framework_unknown():
    files = {"main.py": "print('hello')"}
    assert _detect_framework(files) == ""


def test_find_line_found():
    content = "line one\nline two\nSECURE_HSTS_SECONDS = 100\nline four"
    assert _find_line(content, "SECURE_HSTS_SECONDS") == 3


def test_find_line_not_found():
    content = "line one\nline two"
    assert _find_line(content, "MISSING") is None


def test_has_false_setting_true():
    content = "CSRF_COOKIE_SECURE = False"
    assert _has_false_setting(content, "CSRF_COOKIE_SECURE") is True


def test_has_false_setting_false():
    content = "CSRF_COOKIE_SECURE = True"
    assert _has_false_setting(content, "CSRF_COOKIE_SECURE") is False


def test_has_false_setting_missing():
    content = "DEBUG = True"
    assert _has_false_setting(content, "CSRF_COOKIE_SECURE") is False


# --- Checker metadata ---


def test_checker_name():
    checker = _make_checker()
    assert checker.name == "security_headers"


def test_checker_categories():
    checker = _make_checker()
    assert checker.categories == ["config"]


def test_checker_cannot_auto_fix():
    checker = _make_checker()
    assert checker.can_auto_fix() is False
