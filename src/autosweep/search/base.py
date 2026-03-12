"""SearchProvider interface — base class for web search providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SearchResult:
    """A single search result."""

    title: str
    url: str
    snippet: str


class SearchProvider(ABC):
    """Interface for web search providers."""

    @abstractmethod
    def search(self, query: str) -> list[SearchResult]:
        """Search the web and return results."""

    @abstractmethod
    def fetch_url(self, url: str) -> str:
        """Fetch URL content as markdown."""
