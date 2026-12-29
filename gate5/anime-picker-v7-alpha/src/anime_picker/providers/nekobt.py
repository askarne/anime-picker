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
    MAX_DETAIL_REQUESTS = 40

    async def resolve_media_id(self, anilist_id: int) -> str | None:
        """Resolve a provider-native media_id from an exact AniList ID.

        Fail closed: an absent, malformed, or mismatched mapping is never
        converted into an unscoped search.
        """
        if isinstance(anilist_id, bool) or int(anilist_id) <= 0:
            return None
        try:
            response = await self.client.get(
                f"{self.BASE}/media/resolve",
                params={"id": f"anilist-{int(anilist_id)}"},
            )
            if response.status_code == 429:
                return None
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError, TypeError):
            return None
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            return None
        returned_id = data.get("anilist_id")
        try:
            returned_id = int(returned_id)
        except (TypeError, ValueError):
            return None
        media_id = data.get("media_id")
        if returned_id != int(anilist_id) or not isinstance(media_id, str) or not media_id.strip():
            return None
        return media_id.strip()

    async def search(self, query: str, *, limit: int = 50, sort_by: str = "best", ssid: str | None = None,
                     batch: bool | None = None, media_id: str | None = None, hardsub: bool | None = None,
                     otl: bool | None = None, mtl: bool | None = None,
                     max_pages: int = 20, enrich_batches: bool = True) -> ProviderResult:
        params: dict[str, Any] = {"query": query[:200], "limit": min(max(int(limit), 1), 100), "sort_by": sort_by}
        for key, value in (("batch", batch), ("hardsub", hardsub), ("otl", otl), ("mtl", mtl)):
            if value is not None: params[key] = str(value).lower()
        if media_id:
            # Keep the selected title query together with the exact native
            # media scope. NekoBT documents both filters; dropping query here
            # returns every release attached to a broad/franchise media record
            # (for example, a related season instead of a selected mini-ONA).
            params["media_id"] = media_id
        params["group_secondary"] = "true"
        params["group_parents"] = "true"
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
        # Fetch subsequent pages before enrichment. limit is page size, not
        # a silent total-result cutoff. Bound work and report incomplete coverage.
        page_warnings: list[str] = []
        page_size = params["limit"]
        offset = int(params.get("offset", 0))
        seen_ids = {str(row.get("id")) for row in rows if row.get("id") is not None}
        page_cap = min(max(int(max_pages), 1), 20)
        for _ in range(page_cap - 1):
            data = payload.get("data", payload) if isinstance(payload, dict) else {}
            more = data.get("more") if isinstance(data, dict) else None
            total = data.get("total") if isinstance(data, dict) else None
            if not rows or more is False:
                break
            if isinstance(total, int) and offset + page_size >= total:
                break
            if more is None and total is None and len(rows) < page_size:
                break
            offset += page_size
            try:
                next_response = await self.client.get(f"{self.BASE}/torrents/search", params={**params, "offset": offset}, headers=headers)
                next_response.raise_for_status()
                next_payload = next_response.json()
                next_rows = rows_from_payload(next_payload)
                if next_rows is None or (isinstance(next_payload, dict) and next_payload.get("error") is True):
                    raise ValueError("invalid page")
            except (httpx.HTTPError, ValueError):
                page_warnings.append(f"Pagination stopped at offset {offset}; results may be incomplete.")
                break
            if not next_rows:
                break
            fresh = [row for row in next_rows if row.get("id") is None or str(row["id"]) not in seen_ids]
            if not fresh:
                page_warnings.append("Pagination repeated a page; results may be incomplete.")
                break
            rows.extend(fresh)
            seen_ids.update(str(row["id"]) for row in fresh if row.get("id") is not None)
            payload = next_payload
        else:
            if page_cap > 1:
                page_warnings.append("Pagination safety limit reached; results may be incomplete.")
        items = [item for row in rows if (item := normalize_release(self.name, row)) is not None]
        warnings: list[str] = list(page_warnings)
        semaphore = asyncio.Semaphore(4)

        async def enrich_batch(release):
            # Search rows can omit filecount/batch flags for season packs.
            # Treat a season-scoped result without a parsed episode as a detail
            # candidate; the actual multi-video manifest decides batch status.
            manifest_candidate = (
                release.is_batch
                or (not release.episodes and (release.season_number is not None or bool(media_id)))
            )
            if not manifest_candidate or release.files:
                return
            provider_id = release.provider_ids.get(self.name)
            if not provider_id or not str(provider_id).isdigit():
                warnings.append(f"manifest candidate {provider_id or release.title}: missing numeric provider ID; file manifest unavailable")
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
                warnings.append(f"manifest candidate {provider_id}: detail response has no file manifest")
                return
            merged = dict(release.external_ids.get("raw") or {})
            merged.update(detail)
            # Preserve provider identity/episode metadata even when the
            # manifest is empty or malformed; it remains useful evidence.
            release.external_ids["raw"] = merged
            release.external_ids["raw_episode_ids"] = merged.get("media_episode_ids")
            release.external_ids["raw_media_id"] = merged.get("media_id")
            if not detail["files"]:
                warnings.append(f"manifest candidate {provider_id}: detail endpoint returned an empty file manifest")
                return
            enriched = normalize_release(self.name, merged)
            if enriched is None or not enriched.files:
                warnings.append(f"manifest candidate {provider_id}: file manifest could not be normalized")
                return
            release.files = enriched.files
            release.is_batch = enriched.is_batch
            if release.season_number is None:
                release.season_number = enriched.season_number
            if not release.episodes and enriched.episodes:
                release.episodes = list(enriched.episodes)
            release.external_ids["manifest_declared_file_count"] = enriched.external_ids.get("manifest_declared_file_count")
            release.external_ids["batch_classification_evidence"] = enriched.external_ids.get("batch_classification_evidence")
            release.external_ids["detail_enriched"] = True

        if enrich_batches:
            detail_candidates = [
                item for item in items
                if (item.is_batch or (
                    not item.episodes and (item.season_number is not None or bool(media_id))
                )) and not item.files
            ]
            detail_candidates.sort(key=lambda item: (not bool(item.info_hash), item.title.casefold()))
            await asyncio.gather(*(enrich_batch(item) for item in detail_candidates[:self.MAX_DETAIL_REQUESTS]))
            if len(detail_candidates) > self.MAX_DETAIL_REQUESTS:
                warnings.append("Manifest detail request cap reached; some batch manifests remain unavailable.")
        status = ProviderStatus.PARTIAL if warnings and items else (ProviderStatus.OK if items else ProviderStatus.EMPTY)
        return ProviderResult(self.name, status, items=items, warnings=warnings)
