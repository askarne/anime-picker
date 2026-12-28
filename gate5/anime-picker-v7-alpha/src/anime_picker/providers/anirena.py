"""AniRena read-only search. Title hits are candidates, not identity proof."""
from dataclasses import dataclass, field
import httpx
from ..domain import ProviderStatus, ProviderResult, Release, FileEntry
from .base import HttpProvider

class AniRenaProvider(HttpProvider):
    name = "anirena"
    BASE = "https://www.anirena.com/api/v1"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._rotated_token = ""

    async def search(self, query: str, *, token: str = "", limit: int = 30, **options) -> ProviderResult:
        token = self._rotated_token or token
        if not token:
            return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED, error="Bearer token required")
        if not query.strip():
            return ProviderResult(self.name, ProviderStatus.ERROR, error="Search query required")
        try:
            response = await self.client.post(self.BASE + "/torrents/search",
                json={"q": query[:200], "category": "anime", "per_page": min(max(limit, 1), 100)},
                headers={"Authorization": "Bearer " + token})
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED,
                                      retry_after_seconds=self._retry_after(response))
            if response.status_code in (401, 403):
                return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED, error="Token rejected")
            response.raise_for_status()
            rotated = response.headers.get("X-New-Token")
            if rotated and rotated.strip():
                self._rotated_token = rotated.strip()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE, error="Search request failed")
        if not isinstance(payload, dict) or not isinstance(payload.get("torrents"), list):
            return ProviderResult(self.name, ProviderStatus.INVALID_SCHEMA)
        releases = []
        for row in payload["torrents"]:
            if not isinstance(row, dict) or not isinstance(row.get("title"), str):
                continue
            releases.append(Release(provider=self.name, title=row["title"], size_bytes=0,
                magnet=str(row.get("magnet") or ""), external_ids={"raw": row},
                provider_ids={"torrent_id": row.get("id"), "anime_id": row.get("anime_id")}))
        return ProviderResult(self.name, ProviderStatus.OK if releases else ProviderStatus.EMPTY, releases,
            warnings=["Title search only; identity and file sizes require verification."])
