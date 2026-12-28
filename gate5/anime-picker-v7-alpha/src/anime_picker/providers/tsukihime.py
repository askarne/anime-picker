from __future__ import annotations
from typing import Any
import httpx
from ..domain import ProviderResult, ProviderStatus
from .base import HttpProvider
from .normalization import rows_from_payload, normalize_release, invalid_result

class TsukiHimeProvider(HttpProvider):
    name = "tsukihime"
    BASE = "https://api.tsukihime.org/v1"

    async def search(self, query: str, *, limit: int = 50, offset: int = 0, anime_id: str | None = None,
                     group_id: str | None = None, audiolang: str | None = None, sublang: str | None = None) -> ProviderResult:
        params: dict[str, Any] = {"q": query[:200], "limit": min(max(int(limit), 1), 100), "offset": max(0, int(offset))}
        for key, value in (("anime_id", anime_id), ("group_id", group_id), ("audiolang", audiolang), ("sublang", sublang)):
            if value: params[key] = value
        try:
            response = await self.client.get(f"{self.BASE}/search/torrents", params=params)
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED, retry_after_seconds=self._retry_after(response))
            response.raise_for_status(); payload = response.json()
        except httpx.HTTPStatusError as exc:
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE, error=f"HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError) as exc:
            return ProviderResult(self.name, ProviderStatus.ERROR, error=type(exc).__name__)
        rows = rows_from_payload(payload)
        if rows is None: return invalid_result(self.name, "Expected a list or results/items/torrents array")
        items = [item for row in rows if (item := normalize_release(self.name, row)) is not None]
        return ProviderResult(self.name, ProviderStatus.OK if items else ProviderStatus.EMPTY, items=items)
