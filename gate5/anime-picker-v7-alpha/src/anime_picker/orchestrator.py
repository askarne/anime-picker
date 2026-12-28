from __future__ import annotations
import asyncio
from dataclasses import dataclass, field
from typing import Any, Iterable
from .domain import ProviderResult, ProviderStatus

@dataclass(slots=True)
class SearchReport:
    query: str
    providers: dict[str, ProviderResult] = field(default_factory=dict)

    @property
    def releases(self):
        return [release for result in self.providers.values() for release in result.items]


class SearchOrchestrator:
    """Runs independent provider adapters without allowing one failure to abort the search."""
    def __init__(self, providers: Iterable[Any], *, timeout_seconds: float = 12.0, max_concurrency: int = 4):
        if timeout_seconds <= 0 or max_concurrency < 1:
            raise ValueError("timeout_seconds and max_concurrency must be positive")
        self.providers = tuple(providers)
        names = [str(getattr(provider, "name", type(provider).__name__.lower())) for provider in self.providers]
        if any(not name.strip() for name in names):
            raise ValueError("provider names must be non-empty")
        if len(names) != len(set(names)):
            raise ValueError("provider names must be unique; duplicate names would overwrite results")
        self.timeout_seconds = timeout_seconds
        self._semaphore = asyncio.Semaphore(max_concurrency)

    async def _run_one(self, provider: Any, query: str, options: dict[str, Any]) -> ProviderResult:
        name = str(getattr(provider, "name", type(provider).__name__.lower()))
        async with self._semaphore:
            try:
                result = await asyncio.wait_for(provider.search(query, **options), timeout=self.timeout_seconds)
                if not isinstance(result, ProviderResult):
                    return ProviderResult(name, ProviderStatus.INVALID_SCHEMA, error="Adapter returned an invalid result object")
                if result.provider != name:
                    return ProviderResult(name, ProviderStatus.INVALID_SCHEMA, error="Adapter result provider name does not match its registered name")
                return result
            except asyncio.TimeoutError:
                return ProviderResult(name, ProviderStatus.UNAVAILABLE, error="Provider request timed out")
            except Exception as exc:
                # Deliberately omit exception text: it may contain URLs, headers, or credentials.
                return ProviderResult(name, ProviderStatus.ERROR, error=type(exc).__name__)

    async def search(self, query: str, **options: Any) -> SearchReport:
        safe_query = (query or "")[:200]
        tasks = [self._run_one(provider, safe_query, dict(options)) for provider in self.providers]
        results = await asyncio.gather(*tasks)
        return SearchReport(query=safe_query, providers={result.provider: result for result in results})
