"""AniMap cross-service map and aniSearch cached metadata lookup."""
from dataclasses import dataclass, field
import re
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

    async def anisearch(self, anilist_id: int, *, expected_mal_id: int | None = None,
                        expected_anidb_id: int | None = None) -> AniSearchMapping:
        if isinstance(anilist_id, bool) or not isinstance(anilist_id, int) or anilist_id <= 0:
            raise ValueError("positive AniList ID required")
        try:
            response = await self.client.get(f"{self.BASE}/api/v1/map/anilist/{anilist_id}")
            if response.status_code == 429:
                return AniSearchMapping(ProviderStatus.RATE_LIMITED, anilist_id)
            if response.status_code == 404:
                return AniSearchMapping(ProviderStatus.EMPTY, anilist_id)
            response.raise_for_status()
            mapping = response.json()
        except (httpx.HTTPError, ValueError):
            return AniSearchMapping(ProviderStatus.UNAVAILABLE, anilist_id)
        if not isinstance(mapping, dict) or not isinstance(mapping.get("sources"), list):
            return AniSearchMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
        ids = {}
        for url in mapping["sources"]:
            if not isinstance(url, str):
                return AniSearchMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
            match = re.search(r"/(anisearch|myanimelist|anidb)\\.?(?:com|net)?/(?:anime/)?(\\d+)", url, re.I)
            if match:
                ids.setdefault(match.group(1).casefold(), set()).add(int(match.group(2)))
        # The mapping source URL forms are canonical; parse explicitly as well.
        for service, pattern in (("anisearch", r"anisearch\\.com/anime/(\\d+)"),
                                 ("myanimelist", r"myanimelist\\.net/anime/(\\d+)"),
                                 ("anidb", r"anidb\\.net/anime/(\\d+)")):
            for url in mapping["sources"]:
                if isinstance(url, str):
                    found = re.search(pattern, url, re.I)
                    if found: ids.setdefault(service, set()).add(int(found.group(1)))
        if any(len(values) != 1 for values in ids.values()):
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, warnings=["Conflicting crosswalk IDs"])
        aid = next(iter(ids.get("anisearch", ())), None)
        mal = next(iter(ids.get("myanimelist", ())), None)
        anidb = next(iter(ids.get("anidb", ())), None)
        if aid is None:
            return AniSearchMapping(ProviderStatus.EMPTY, anilist_id, mal_id=mal, anidb_id=anidb)
        if expected_mal_id is not None and mal != expected_mal_id:
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                                    warnings=["AniMap MAL crosswalk conflicts with selected identity"])
        if expected_anidb_id is not None and anidb != expected_anidb_id:
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                                    warnings=["AniMap AniDB crosswalk conflicts with selected identity"])
        try:
            response = await self.client.get(f"{self.BASE}/api/anisearch/{aid}")
            if response.status_code == 404:
                return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                                        warnings=["aniSearch record not present in AniMap snapshot"])
            response.raise_for_status()
            record = response.json()
        except (httpx.HTTPError, ValueError):
            return AniSearchMapping(ProviderStatus.PARTIAL, anilist_id, aid, mal, anidb,
                                    warnings=["aniSearch metadata endpoint unavailable"])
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
