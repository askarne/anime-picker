"""Aniworks public anime ID mapping snapshot (not an episode mapping)."""
from dataclasses import dataclass
import httpx
from ..domain import ProviderStatus
from .base import HttpProvider

@dataclass
class AniworksMapping:
    status: ProviderStatus
    anilist_id: int
    aniworks_id: int | None = None
    mal_id: int | None = None

class AniworksProvider(HttpProvider):
    name = "aniworks"
    URL = "https://api.aniworks.net/records/api/mapping/anime.json"

    async def resolve(self, anilist_id: int, *, expected_mal_id: int | None = None) -> AniworksMapping:
        if isinstance(anilist_id, bool) or not isinstance(anilist_id, int) or anilist_id <= 0:
            raise ValueError("positive AniList anime ID required")
        if expected_mal_id is not None and (isinstance(expected_mal_id, bool) or not isinstance(expected_mal_id, int) or expected_mal_id <= 0):
            raise ValueError("positive MAL ID required")
        try:
            response = await self.client.get(self.URL)
            if response.status_code == 429:
                return AniworksMapping(ProviderStatus.RATE_LIMITED, anilist_id)
            response.raise_for_status()
            rows = response.json()
        except (httpx.HTTPError, ValueError):
            return AniworksMapping(ProviderStatus.UNAVAILABLE, anilist_id)
        if not isinstance(rows, list):
            return AniworksMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
        matches = []
        for row in rows:
            if not isinstance(row, dict):
                return AniworksMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
            if row.get("anilist") != anilist_id:
                continue
            aid, mal = row.get("aniworks"), row.get("mal")
            if isinstance(aid, bool) or not isinstance(aid, int) or aid <= 0:
                return AniworksMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
            if mal is not None and (isinstance(mal, bool) or not isinstance(mal, int) or mal <= 0):
                return AniworksMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
            matches.append((aid, mal))
        if not matches:
            return AniworksMapping(ProviderStatus.EMPTY, anilist_id)
        if len(set(matches)) != 1:
            return AniworksMapping(ProviderStatus.PARTIAL, anilist_id)
        aid, mal = matches[0]
        if expected_mal_id is not None and mal != expected_mal_id:
            return AniworksMapping(ProviderStatus.PARTIAL, anilist_id)
        return AniworksMapping(ProviderStatus.OK, anilist_id, aid, mal)
