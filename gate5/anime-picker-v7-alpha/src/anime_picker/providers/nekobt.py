from __future__ import annotations
from typing import Any
import httpx
from ..domain import ProviderResult, ProviderStatus
from .base import HttpProvider
from .normalization import rows_from_payload, normalize_release, invalid_result

class NekoBTProvider(HttpProvider):
    name = "nekobt"
    BASE = "https://nekobt.to/api/v1"

    async def search(self, query: str, *, limit: int = 50, sort_by: str = "best", ssid: str | None = None,
                     batch: bool | None = None, media_id: str | None = None, hardsub: bool | None = None,
                     otl: bool | None = None, mtl: bool | None = None) -> ProviderResult:
        params: dict[str, Any] = {"query": query[:200], "limit": min(max(int(limit), 1), 100), "sort_by": sort_by}
        for key, value in (("batch", batch), ("hardsub", hardsub), ("otl", otl), ("mtl", mtl)):
            if value is not None: params[key] = str(value).lower()
        if media_id: params["media_id"] = media_id
        headers = {"Cookie": f"ssid={ssid}"} if ssid else {}
        try:
            response = await self.client.get(f"{self.BASE}/torrents/search", params=params, headers=headers)
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED, retry_after_seconds=self._retry_after(response))
            if response.status_code in (401, 403):
                return ProviderResult(self.name, ProviderStatus.AUTH_REQUIRED, error=f"HTTP {response.status_code}")
            response.raise_for_status(); payload = response.json()
        except httpx.HTTPStatusError as exc:
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE, error=f"HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError) as exc:
            return ProviderResult(self.name, ProviderStatus.ERROR, error=type(exc).__name__)
        if isinstance(payload, dict) and payload.get("error") is True:
            return ProviderResult(self.name, ProviderStatus.ERROR, error=str(payload.get("message") or "Provider error"))
        rows = rows_from_payload(payload)
        if rows is None: return invalid_result(self.name, "Expected a list or data/results/items/torrents array")
        items = [item for row in rows if (item := normalize_release(self.name, row)) is not None]
        return ProviderResult(self.name, ProviderStatus.OK if items else ProviderStatus.EMPTY, items=items)
