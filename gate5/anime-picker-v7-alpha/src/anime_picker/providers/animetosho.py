"""AnimeTosho.xyz successor feed adapter; legacy .org feed is retired."""
import os
import httpx
from ..domain import ProviderStatus, ProviderResult, Release
from .base import HttpProvider

class AnimeToshoProvider(HttpProvider):
    name = "animetosho"
    URL = "https://feed.animetosho.xyz/feed/json"

    async def search(self, query: str, *, limit: int = 30, **options) -> ProviderResult:
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Query required")
        base = os.getenv("ANIMETOSHO_FEED_URL", self.URL).strip()
        if not base.startswith("https://"):
            return ProviderResult(self.name, ProviderStatus.DISABLED,
                error="AnimeTosho feed disabled: HTTPS endpoint required")
        try:
            response = await self.client.get(base, params={"q": query[:200]})
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                    retry_after_seconds=self._retry_after(response))
            if response.status_code in (401, 403, 404, 410, 503):
                return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
                    error=f"AnimeTosho.xyz feed unavailable (HTTP {response.status_code})",
                    warnings=["Legacy animetosho.org feed is retired; successor endpoint did not respond."])
            response.raise_for_status()
            rows = response.json()
        except (httpx.HTTPError, ValueError):
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE,
                error="AnimeTosho.xyz feed unavailable",
                warnings=["Source is marked unavailable; other providers continue."])
        if not isinstance(rows, list):
            return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA,
                error="Expected JSON array from AnimeTosho.xyz")
        releases = []
        for row in rows[:max(1, min(limit, 100))]:
            if not isinstance(row, dict) or not isinstance(row.get("title"), str):
                continue
            def count(key):
                value = row.get(key)
                return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0
            releases.append(Release(provider=self.name, title=row["title"],
                size_bytes=count("total_size"), seeders=count("seeders"), leechers=count("leechers"),
                magnet=str(row.get("magnet_uri") or row.get("magnet") or ""),
                page_url=str(row.get("link") or ""), info_hash=str(row.get("info_hash") or ""),
                external_ids={"raw": row}))
        return ProviderResult(self.name, ProviderStatus.OK if releases else ProviderStatus.EMPTY, releases,
            warnings=["AnimeTosho.xyz successor/archive source; title matches do not prove identity.",
                      "Verify season and episode labels from release metadata before binding files."])
