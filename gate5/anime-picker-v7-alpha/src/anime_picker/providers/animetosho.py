"""Historical AnimeTosho feed. No fresh releases expected after shutdown."""
import httpx
from ..domain import ProviderStatus, ProviderResult, Release
from .base import HttpProvider

class AnimeToshoProvider(HttpProvider):
    name = "animetosho"
    URL = "https://feed.animetosho.org/json"

    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Query required")
        try:
            response = await self.client.get(self.URL, params={"q": query[:200]})
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                    retry_after_seconds=self._retry_after(response))
            response.raise_for_status()
            rows = response.json()
        except (httpx.HTTPError, ValueError):
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE, error="Historical feed unavailable")
        if not isinstance(rows, list):
            return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA)
        releases = []
        for row in rows[:max(1, min(limit, 100))]:
            if not isinstance(row, dict) or not isinstance(row.get("title"), str):
                continue
            def count(key):
                value = row.get(key)
                return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0
            releases.append(Release(provider=self.name, title=row["title"],
                size_bytes=count("total_size"), seeders=count("seeders"), leechers=count("leechers"),
                magnet=str(row.get("magnet_uri") or ""), page_url=str(row.get("link") or ""),
                info_hash=str(row.get("info_hash") or ""), external_ids={"raw": row}))
        return ProviderResult(self.name, ProviderStatus.OK if releases else ProviderStatus.EMPTY, releases,
            warnings=["Historical archive; title matches do not prove identity or current availability."])
