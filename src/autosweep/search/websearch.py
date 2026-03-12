"""Web search implementation using httpx."""

from __future__ import annotations

import logging
import re
from urllib.parse import urlparse

import httpx

from autosweep.search.base import SearchProvider, SearchResult

log = logging.getLogger(__name__)

# Internal/private IP ranges to block (SSRF prevention)
_BLOCKED_HOSTS = {
    "localhost", "127.0.0.1", "0.0.0.0", "[::1]", "::1",
    "169.254.169.254",  # AWS metadata
    "metadata.google.internal",  # GCP metadata
}

_PRIVATE_IP_PREFIXES = ("10.", "172.16.", "172.17.", "172.18.", "172.19.",
                         "172.20.", "172.21.", "172.22.", "172.23.", "172.24.",
                         "172.25.", "172.26.", "172.27.", "172.28.", "172.29.",
                         "172.30.", "172.31.", "192.168.")

# Patterns that indicate sensitive data — should not appear in search queries
_SENSITIVE_PATTERNS = re.compile(
    r"(sk-[a-zA-Z0-9]{10,}|api[_-]?key|password\s*=|secret\s*=|token\s*=|"
    r"-----BEGIN\s+(RSA|PRIVATE|CERTIFICATE))",
    re.IGNORECASE,
)


def _is_safe_url(url: str) -> bool:
    """Check if a URL is safe to fetch (not internal/private)."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return False

    if parsed.scheme not in ("http", "https"):
        return False

    hostname = parsed.hostname or ""

    if hostname in _BLOCKED_HOSTS:
        return False

    return not any(hostname.startswith(prefix) for prefix in _PRIVATE_IP_PREFIXES)


def sanitize_query(query: str) -> str:
    """Remove sensitive data from a search query."""
    # Remove anything that looks like code
    lines = query.splitlines()
    safe_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # Skip lines that look like code
        if line.startswith(("def ", "class ", "import ", "from ", "    ", "\t")):
            continue
        # Remove sensitive patterns
        if _SENSITIVE_PATTERNS.search(line):
            continue
        safe_lines.append(line)

    result = " ".join(safe_lines)
    # Final cleanup — remove any remaining sensitive tokens
    result = _SENSITIVE_PATTERNS.sub("", result)
    return result.strip()


class HttpxSearchProvider(SearchProvider):
    """Search provider using httpx for HTTP requests.

    Uses a simple search API approach. In production, would be replaced
    with a proper search API (Google, Bing, Tavily).
    """

    def __init__(self, timeout: int = 15) -> None:
        self.timeout = timeout

    def search(self, query: str) -> list[SearchResult]:
        try:
            response = httpx.get(
                "https://api.duckduckgo.com/",
                params={"q": query, "format": "json", "no_html": 1},
                timeout=self.timeout,
            )
            if response.status_code != 200:
                return []

            data = response.json()
            results = []

            # DuckDuckGo Instant Answer API
            for item in data.get("Results", []) + data.get("RelatedTopics", []):
                if isinstance(item, dict) and "Text" in item:
                    results.append(SearchResult(
                        title=item.get("Text", "")[:100],
                        url=item.get("FirstURL", ""),
                        snippet=item.get("Text", ""),
                    ))

            return results

        except Exception as e:
            log.warning("Search failed: %s", e)
            return []

    def fetch_url(self, url: str) -> str:
        if not _is_safe_url(url):
            log.warning("Blocked unsafe URL: %s", url)
            return ""

        try:
            response = httpx.get(url, timeout=self.timeout, follow_redirects=True)
            if response.status_code != 200:
                return ""
            return response.text

        except Exception as e:
            log.warning("Fetch failed for %s: %s", url, e)
            return ""


class SearchCache:
    """In-memory cache for search results (per session)."""

    def __init__(self) -> None:
        self._cache: dict[str, list[SearchResult]] = {}

    def get(self, query: str) -> list[SearchResult] | None:
        return self._cache.get(query)

    def set(self, query: str, results: list[SearchResult], sensitive: bool = False) -> None:
        if sensitive:
            return  # Never cache sensitive data
        self._cache[query] = results
