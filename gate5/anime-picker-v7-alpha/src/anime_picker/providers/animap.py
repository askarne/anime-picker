"""AniMap + Fribb crosswalk fallback and cached aniSearch metadata."""
from dataclasses import dataclass, field
from urllib.parse import urlparse
import httpx
from ..domain import ProviderStatus
from .base import HttpProvider

@dataclass
class AniSearchMapping:
    status: ProviderStatus
    anilist_id: int
    anisearch_id: int | None = None
    mal_id: int | None = None
    anidb_id: int | None = None
    record: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

class AniMapProvider(HttpProvider):
    name = "animap"
    BASE = "https://animap.id"
    FRIBB_URL = "https://raw.githubusercontent.com/Fribb/anime-lists/master/anime-list-full.json"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._fribb_rows = None
        self._fribb_failed = False

    async def _fribb_mapping(self, anilist_id: int):
        if self._fribb_rows is None and not self._fribb_failed:
            try:
                response = await self.client.get(self.FRIBB_URL)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, list):
                    self._fribb_failed = True
                else:
                    self._fribb_rows = payload
            except (httpx.HTTPError, ValueError):
                self._fribb_failed = True
        if self._fribb_rows is None:
            return None
        matches = [row for row in self._fribb_rows if isinstance(row, dict)
                   and row.get("anilist_id") == anilist_id]
        if len(matches) != 1:
            return {"conflict": True} if len(matches) > 1 else None
        row = matches[0]
        def valid(key):
            value = row.get(key)
            return value if type(value) is int and value > 0 else None
        return {"anisearch": valid("anisearch_id"), "myanimelist": valid("mal_id"),
                "anidb": valid("anidb_id")}

    @staticmethod
    def _ids_from_sources(sources):
        ids = {}
        hosts = {"anisearch.com": "anisearch", "myanimelist.net": "myanimelist",
                 "anidb.net": "anidb"}
        for url in sources:
            if not isinstance(url, str):
                return None
            parsed = urlparse(url)
            host = (parsed.hostname or "").casefold().removeprefix("www.")
            service = hosts.get(host)
            segments = [part for part in parsed.path.split("/") if part]
            raw_id = segments[1].split(",", 1)[0] if len(segments) >= 2 else ""
            if service and len(segments) >= 2 and segments[0] == "anime" and raw_id.isdigit():
                ids.setdefault(service, set()).add(int(raw_id))
        if any(len(values) != 1 for values in ids.values()):
            return {"conflict": True}
        return {service: next(iter(values)) for service, values in ids.items()}

    async def anisearch(self, anilist_id: int, *, expected_mal_id: int | None = None,
                        expected_anidb_id: int | None = None) -> AniSearchMapping:
        if isinstance(anilist_id, bool) or not isinstance(anilist_id, int) or anilist_id <= 0:
            raise ValueError("positive AniList ID required")
        api_ids = None
        api_error = False
        try:
            response = await self.client.get(f"{self.BASE}/api/v1/map/anilist/{anilist_id}")
            if response.status_code == 429:
                return AniSearchMapping(ProviderStatus.RATE_LIMITED, anilist_id)
            if response.status_code == 200:
                mapping = response.json()
                if not isinstance(mapping, dict) or not isinstance(mapping.get("sources"), list):
                    return AniSearchMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
                api_ids = self._ids_from_sources(mapping["sources"])
            elif response.status_code == 404:
                api_ids = None
            else:
                response.raise_for_status()
        except (httpx.HTTPError, ValueError):
            api_error = True
        fallback = await self._fribb_mapping(anilist_id) if api_ids is None or api_error or not api_ids.get("anisearch") else None
        if api_ids and api_ids.get("conflict"):
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id,
                warnings=["AniMap contains conflicting service IDs"])
        if fallback and fallback.get("conflict"):
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id,
                warnings=["Fribb mapping contains multiple AniList matches"])
        ids = dict(api_ids or {})
        if fallback:
            for key, value in fallback.items():
                if value is not None and key in ids and ids[key] != value:
                    return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id,
                        warnings=[f"AniMap and Fribb disagree on {key} ID"])
                if value is not None:
                    ids.setdefault(key, value)
        aid, mal, anidb = ids.get("anisearch"), ids.get("myanimelist"), ids.get("anidb")
        if aid is None:
            status = ProviderStatus.UNAVAILABLE if api_error and fallback is None else ProviderStatus.EMPTY
            return AniSearchMapping(status, anilist_id, mal_id=mal, anidb_id=anidb,
                warnings=["AniSearch ID not found in AniMap or Fribb crosswalk"])
        if expected_mal_id is not None and mal != expected_mal_id:
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                warnings=["MAL crosswalk missing or conflicts with selected identity"])
        if expected_anidb_id is not None and anidb != expected_anidb_id:
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                warnings=["AniDB crosswalk missing or conflicts with selected identity"])
        try:
            response = await self.client.get(f"{self.BASE}/api/anisearch/{aid}")
            if response.status_code == 404:
                return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                    warnings=["aniSearch record not present in AniMap snapshot; IDs came from crosswalk"])
            response.raise_for_status()
            record = response.json()
        except (httpx.HTTPError, ValueError):
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                warnings=["aniSearch metadata endpoint unavailable; crosswalk retained"])
        if not isinstance(record, dict) or record.get("id") != aid:
            return AniSearchMapping(ProviderStatus.INVALID_SCHEMA, anilist_id, aid, mal, anidb)
        external = record.get("external_ids") or {}
        if not isinstance(external, dict):
            return AniSearchMapping(ProviderStatus.INVALID_SCHEMA, anilist_id, aid, mal, anidb)
        if mal is not None and external.get("myanimelist") != mal:
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                warnings=["aniSearch reverse MAL mapping mismatch"])
        if anidb is not None and external.get("anidb") != anidb:
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                warnings=["aniSearch reverse AniDB mapping mismatch"])
        return AniSearchMapping(ProviderStatus.OK, anilist_id, aid, mal, anidb, record)
