from __future__ import annotations
from typing import Any
import httpx
import asyncio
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
        warnings: list[str] = []
        semaphore = asyncio.Semaphore(4)

        async def enrich_batch(release):
            if not release.is_batch or release.files:
                return
            provider_id = release.provider_ids.get(self.name)
            if not provider_id or not str(provider_id).isdigit():
                warnings.append(f"batch {provider_id or release.title}: missing numeric provider ID; file manifest unavailable")
                return
            async with semaphore:
                try:
                    detail_response = await self.client.get(f"{self.BASE}/torrents/{provider_id}", headers=headers)
                    if detail_response.status_code == 429:
                        warnings.append(f"batch {provider_id}: detail endpoint rate-limited")
                        return
                    detail_response.raise_for_status()
                    detail_payload = detail_response.json()
                except (httpx.HTTPError, ValueError):
                    warnings.append(f"batch {provider_id}: detail request failed")
                    return
            if not isinstance(detail_payload, dict) or detail_payload.get("error") is True:
                warnings.append(f"batch {provider_id}: invalid detail response")
                return
            detail = detail_payload.get("data")
            if not isinstance(detail, dict) or not isinstance(detail.get("files"), list):
                warnings.append(f"batch {provider_id}: detail response has no file manifest")
                return
            merged = dict(release.external_ids.get("raw") or {})
            merged.update(detail)
            enriched = normalize_release(self.name, merged)
            if enriched is None or not enriched.files:
                warnings.append(f"batch {provider_id}: file manifest could not be normalized")
                return
            release.files = enriched.files
            # Keep the complete provider detail payload: NekoBT exposes the
            # authoritative AniList identity here, not necessarily in search rows.
            release.external_ids["raw"] = merged
            release.external_ids["raw_episode_ids"] = merged.get("media_episode_ids")
            release.external_ids["raw_media_id"] = merged.get("media_id")
            release.external_ids["manifest_declared_file_count"] = enriched.external_ids.get("manifest_declared_file_count")
            release.external_ids["detail_enriched"] = True

        await asyncio.gather(*(enrich_batch(item) for item in items))
        status = ProviderStatus.PARTIAL if warnings and items else (ProviderStatus.OK if items else ProviderStatus.EMPTY)
        return ProviderResult(self.name, status, items=items, warnings=warnings)
