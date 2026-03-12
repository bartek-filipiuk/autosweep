"""Tests for search/websearch.py — TDD."""

from unittest.mock import MagicMock, patch

from autosweep.search.base import SearchResult
from autosweep.search.websearch import HttpxSearchProvider, SearchCache


class TestHttpxSearchProvider:
    def test_implements_interface(self):
        """Should implement SearchProvider interface."""
        from autosweep.search.base import SearchProvider
        provider = HttpxSearchProvider()
        assert isinstance(provider, SearchProvider)

    @patch("autosweep.search.websearch.httpx")
    def test_search_returns_results(self, mock_httpx):
        """Should parse search results from response."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "RelatedTopics": [
                {"Text": "Result 1", "FirstURL": "https://example.com/1"},
                {"Text": "Result 2", "FirstURL": "https://example.com/2"},
            ]
        }
        mock_httpx.get.return_value = mock_response

        provider = HttpxSearchProvider()
        results = provider.search("python best practices")

        assert len(results) == 2
        assert results[0].title == "Result 1"
        assert results[0].url == "https://example.com/1"

    @patch("autosweep.search.websearch.httpx")
    def test_search_handles_error(self, mock_httpx):
        """Should return empty list on HTTP error."""
        mock_httpx.get.side_effect = Exception("Network error")

        provider = HttpxSearchProvider()
        results = provider.search("test query")

        assert results == []

    @patch("autosweep.search.websearch.httpx")
    def test_fetch_url_returns_text(self, mock_httpx):
        """Should fetch URL and return text content."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "<html><body><p>Hello world</p></body></html>"
        mock_httpx.get.return_value = mock_response

        provider = HttpxSearchProvider()
        content = provider.fetch_url("https://example.com")

        assert "Hello" in content

    @patch("autosweep.search.websearch.httpx")
    def test_fetch_url_handles_error(self, mock_httpx):
        """Should return empty string on error."""
        mock_httpx.get.side_effect = Exception("Timeout")

        provider = HttpxSearchProvider()
        content = provider.fetch_url("https://example.com")

        assert content == ""


class TestHttpxSearchProviderSecurity:
    def test_rejects_internal_urls(self):
        """Should reject URLs pointing to internal services (SSRF prevention)."""
        provider = HttpxSearchProvider()

        for url in [
            "http://localhost/admin",
            "http://127.0.0.1:8080/secret",
            "http://0.0.0.0/internal",
            "http://169.254.169.254/latest/meta-data",  # AWS metadata
            "http://[::1]/admin",
            "http://10.0.0.1/internal",
            "http://192.168.1.1/router",
            "http://172.16.0.1/private",
        ]:
            content = provider.fetch_url(url)
            assert content == "", f"Should reject internal URL: {url}"

    def test_rejects_file_urls(self):
        """Should reject file:// URLs."""
        provider = HttpxSearchProvider()
        assert provider.fetch_url("file:///etc/passwd") == ""

    def test_search_query_no_source_code(self):
        """Search queries should not contain raw source code."""
        # This is a design guideline check — the method itself doesn't
        # filter, but callers should not pass code. Test the sanitizer.
        from autosweep.search.websearch import sanitize_query
        query = sanitize_query("def secret_function():\n    api_key = 'sk-123'\n    return api_key")
        assert "sk-" not in query
        assert "api_key" not in query


class TestSearchCache:
    def test_empty_cache(self):
        cache = SearchCache()
        assert cache.get("test") is None

    def test_set_and_get(self):
        cache = SearchCache()
        results = [SearchResult(title="T", url="U", snippet="S")]
        cache.set("query1", results)
        assert cache.get("query1") == results

    def test_cache_hit_avoids_search(self):
        cache = SearchCache()
        results = [SearchResult(title="Cached", url="U", snippet="S")]
        cache.set("python best practices", results)

        # Second lookup should return cached
        cached = cache.get("python best practices")
        assert cached is not None
        assert cached[0].title == "Cached"

    def test_different_queries_different_results(self):
        cache = SearchCache()
        cache.set("q1", [SearchResult("A", "U", "S")])
        cache.set("q2", [SearchResult("B", "U", "S")])
        assert cache.get("q1")[0].title == "A"
        assert cache.get("q2")[0].title == "B"

    def test_no_sensitive_data_cached(self):
        """Cache should not store results containing secrets."""
        cache = SearchCache()
        results = [SearchResult("T", "U", "api_key=sk-12345")]
        cache.set("query", results, sensitive=True)
        assert cache.get("query") is None
