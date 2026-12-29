from __future__ import annotations
from typing import Any
from dataclasses import dataclass
import asyncio
import httpx
from ..domain import ProviderResult, ProviderStatus
from .base import HttpProvider
from .normalization import rows_from_payload, normalize_release, invalid_result

@dataclass(frozen=True, slots=True)
class TsukiHimeAnimeIdentity:
    tsukihime_id: int
    anilist_id: int
    mal_id: int
    anidb_id: int


class TsukiHimeProvider(HttpProvider):
    name = "tsukihime"
    BASE = "https://api.tsukihime.org/v1"
    MAX_DETAIL_REQUESTS = 40

    @staticmethod
    def _anime_record(payload: object) -> dict[str, Any] | None:
        """Accept documented direct records and common API data envelopes."""
        if not isinstance(payload, dict) or payload.get("error") is True:
            return None
        candidates = [payload]
        for key in ("data", "anime", "result"):
            value = payload.get(key)
            if isinstance(value, dict):
                candidates.insert(0, value)
        for candidate in candidates:
            # Some endpoints wrap the actual anime record one level deeper.
            nested = candidate.get("anime")
            if isinstance(nested, dict):
                candidates.insert(0, nested)
        for candidate in candidates:
            if any(key in candidate for key in ("anilist", "anilist_id", "anilistId")):
                return candidate
        return None

    @staticmethod
    def _positive_id(*values: object) -> int | None:
        for value in values:
            if isinstance(value, bool):
                continue
            if isinstance(value, int) and value > 0:
                return value
            if isinstance(value, str) and value.strip().isdigit() and int(value.strip()) > 0:
                return int(value.strip())
        return None

    async def resolve_anime_id(self, anilist_id: int) -> str | None:
        """Resolve TsukiHime's numeric anime ID from an exact AniList ID."""
        if isinstance(anilist_id, bool) or int(anilist_id) <= 0:
            return None
        try:
            response = await self.client.get(f"{self.BASE}/animes/anilist/{int(anilist_id)}")
            if response.status_code == 429:
                return None
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError, TypeError):
            return None
        record = self._anime_record(payload)
        if record is None:
            return None
        returned_anilist = self._positive_id(
            record.get("anilist"), record.get("anilist_id"), record.get("anilistId")
        )
        provider_id = self._positive_id(record.get("id"), record.get("anime_id"))
        if returned_anilist != int(anilist_id) or provider_id is None:
            return None
        return str(provider_id)

    async def resolve_anime_identity(self, anilist_id: int, mal_id: int) -> TsukiHimeAnimeIdentity | None:
        """Resolve an exact AniList/MAL/AniDB crosswalk from TsukiHime."""
        if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0
               for value in (anilist_id, mal_id)):
            return None
        try:
            response = await self.client.get(f"{self.BASE}/animes/mal/{mal_id}")
            if response.status_code == 429:
                return None
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError, TypeError):
            return None
        record = self._anime_record(payload)
        if record is None:
            return None
        provider_id = self._positive_id(record.get("id"), record.get("anime_id"))
        returned_anilist = self._positive_id(
            record.get("anilist"), record.get("anilist_id"), record.get("anilistId")
        )
        returned_mal = self._positive_id(record.get("mal"), record.get("mal_id"), record.get("malId"))
        returned_anidb = self._positive_id(record.get("anidb"), record.get("anidb_id"), record.get("anidbId"))
        if (provider_id is None or returned_anilist != anilist_id
                or returned_mal != mal_id or returned_anidb is None):
            return None
        return TsukiHimeAnimeIdentity(provider_id, returned_anilist, returned_mal, returned_anidb)

    async def resolve_anime_crosswalk(self, anilist_id: int, expected_mal_id: int | None = None) -> TsukiHimeAnimeIdentity | None:
        """Resolve AniList directly when the candidate has no usable MAL crosswalk."""
        if isinstance(anilist_id, bool) or not isinstance(anilist_id, int) or anilist_id <= 0:
            return None
        try:
            response = await self.client.get(f"{self.BASE}/animes/anilist/{anilist_id}")
            if response.status_code == 429:
                return None
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError, TypeError):
            return None
        record = self._anime_record(payload)
        if record is None:
            return None
        provider_id = self._positive_id(record.get("id"), record.get("anime_id"))
        returned_anilist = self._positive_id(
            record.get("anilist"), record.get("anilist_id"), record.get("anilistId")
        )
        returned_mal = self._positive_id(record.get("mal"), record.get("mal_id"), record.get("malId"))
        returned_anidb = self._positive_id(record.get("anidb"), record.get("anidb_id"), record.get("anidbId"))
        if (provider_id is None or returned_anilist != anilist_id or returned_anidb is None
                or (expected_mal_id is not None and returned_mal != expected_mal_id)):
            return None
        if returned_mal is None:
            return None
        return TsukiHimeAnimeIdentity(provider_id, returned_anilist, returned_mal, returned_anidb)

    async def search(self, query: str, *, limit: int = 50, offset: int = 0, anime_id: str | None = None,
                     group_id: str | None = None, audiolang: str | None = None, sublang: str | None = None) -> ProviderResult:
        params: dict[str, Any] = {"q": query[:200], "limit": min(max(int(limit), 1), 100), "offset": max(0, int(offset))}
        endpoint = f"{self.BASE}/search/torrents"
        if anime_id:
            # The list endpoint accepts an exact anime_id without a title query.
            endpoint = f"{self.BASE}/torrents"
            params.pop("q")
        for key, value in (("anime_id", anime_id), ("group_id", group_id), ("audiolang", audiolang), ("sublang", sublang)):
            if value: params[key] = value
        try:
            response = await self.client.get(endpoint, params=params)
            if response.status_code == 429:
                return ProviderResult(self.name, ProviderStatus.RATE_LIMITED, retry_after_seconds=self._retry_after(response))
            response.raise_for_status(); payload = response.json()
        except httpx.HTTPStatusError as exc:
            return ProviderResult(self.name, ProviderStatus.UNAVAILABLE, error=f"HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError) as exc:
            return ProviderResult(self.name, ProviderStatus.ERROR, error=type(exc).__name__)
        rows = rows_from_payload(payload)
        if rows is None: return invalid_result(self.name, "Expected a list or results/items/torrents array")
        # Fetch subsequent pages before enrichment. limit is page size, not
        # a silent total-result cutoff. Bound work and report incomplete coverage.
        page_warnings: list[str] = []
        page_size = params["limit"]
        offset = int(params.get("offset", 0))
        seen_ids = {str(row.get("id")) for row in rows if row.get("id") is not None}
        for _ in range(19):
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
                next_response = await self.client.get(endpoint, params={**params, "offset": offset})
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
            page_warnings.append("Pagination safety limit reached; results may be incomplete.")
        items = [item for row in rows if (item := normalize_release(self.name, row)) is not None]
        warnings: list[str] = list(page_warnings)
        semaphore = asyncio.Semaphore(4)

        async def enrich_batch(release):
            # Search rows often omit filecount and therefore cannot identify
            # season packs as batches. A season-scoped release with no parsed
            # episode is a manifest candidate: inspect its detail payload, then
            # let the actual multi-video manifest decide whether it is a batch.
            manifest_candidate = (
                release.is_batch
                or (not release.episodes and (release.season_number is not None or bool(anime_id)))
            )
            if not manifest_candidate or release.files:
                return
            provider_id = release.provider_ids.get(self.name)
            if not provider_id or not str(provider_id).isdigit():
                warnings.append(f"manifest candidate {provider_id or release.title}: missing numeric provider ID; file manifest unavailable")
                return
            async with semaphore:
                try:
                    detail_response = await self.client.get(f"{self.BASE}/torrents/{provider_id}")
                    if detail_response.status_code == 429:
                        warnings.append(f"batch {provider_id}: detail endpoint rate-limited")
                        return
                    detail_response.raise_for_status()
                    detail_payload = detail_response.json()
                except (httpx.HTTPError, ValueError):
                    warnings.append(f"batch {provider_id}: detail request failed")
                    return
            # The documented detail endpoint returns one torrent object (often
            # wrapped as {"error": false, "data": {...}}), unlike search's
            # results array. Accept that object shape first; retain the array
            # fallback for compatible response variants.
            detail = detail_payload.get("data") if isinstance(detail_payload, dict) else None
            if not isinstance(detail, dict):
                # Some live TsukiHime responses expose the torrent detail object
                # directly at the JSON root rather than under "data".
                if isinstance(detail_payload, dict) and isinstance(detail_payload.get("files"), list):
                    detail = detail_payload
                else:
                    detail_rows = rows_from_payload(detail_payload)
                    detail = detail_rows[0] if detail_rows else None
            if not isinstance(detail, dict):
                warnings.append(f"batch {provider_id}: invalid or empty detail response")
                return
            if not isinstance(detail.get("files"), list):
                warnings.append(f"batch {provider_id}: detail response has no file manifest")
                return
            merged = dict(release.external_ids.get("raw") or {})
            merged.update(detail)
            # Preserve detail metadata for exact identity checks and later
            # provenance use, even when this provider has no usable file list.
            # The raw payload is never serialized by the public API.
            release.external_ids["raw"] = merged
            if not detail["files"]:
                warnings.append(f"batch {provider_id}: detail endpoint returned an empty file manifest")
                return
            enriched = normalize_release(self.name, merged)
            if enriched is None:
                warnings.append(f"batch {provider_id}: detail metadata could not be normalized (missing release title)")
                return
            if not enriched.files:
                warnings.append(f"batch {provider_id}: detail file entries could not be normalized")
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

        detail_candidates = [
            item for item in items
            if item.is_batch or (
                not item.episodes and (item.season_number is not None or bool(anime_id))
            )
        ]
        detail_candidates.sort(key=lambda item: (not bool(item.info_hash), item.title.casefold()))
        await asyncio.gather(*(enrich_batch(item) for item in detail_candidates[:self.MAX_DETAIL_REQUESTS]))
        if len(detail_candidates) > self.MAX_DETAIL_REQUESTS:
            warnings.append("Manifest detail request cap reached; some batch manifests remain unavailable.")
        status = ProviderStatus.PARTIAL if warnings and items else (ProviderStatus.OK if items else ProviderStatus.EMPTY)
        return ProviderResult(self.name, status, items=items, warnings=warnings)
