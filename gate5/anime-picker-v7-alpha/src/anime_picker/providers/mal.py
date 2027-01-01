"""Official MAL public anime metadata. Requires an application client ID."""
from dataclasses import dataclass, field
import httpx
from ..domain import ProviderStatus
from .base import HttpProvider

@dataclass
class MalAnime:
    status: ProviderStatus
    mal_id: int
    data: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    retry_after_seconds: float | None = None

class MalProvider(HttpProvider):
    name = "mal"
    BASE = "https://api.myanimelist.net/v2"

    async def anime(self, mal_id: int, *, client_id: str) -> MalAnime:
        if isinstance(mal_id, bool) or not isinstance(mal_id, int) or mal_id <= 0:
            raise ValueError("positive MAL anime ID required")
        if not client_id.strip():
            return MalAnime(ProviderStatus.AUTH_REQUIRED, mal_id)
        try:
            response = await self.client.get(f"{self.BASE}/anime/{mal_id}",
                params={"fields": "alternative_titles,media_type,num_episodes,start_season,related_anime"},
                headers={"X-MAL-CLIENT-ID": client_id.strip()})
            if response.status_code == 429:
                return MalAnime(ProviderStatus.RATE_LIMITED, mal_id,
                    retry_after_seconds=self._retry_after(response))
            if response.status_code in (401, 403):
                return MalAnime(ProviderStatus.AUTH_REQUIRED, mal_id)
            if response.status_code == 404:
                return MalAnime(ProviderStatus.EMPTY, mal_id)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError):
            return MalAnime(ProviderStatus.UNAVAILABLE, mal_id)
        if not isinstance(data, dict) or type(data.get("id")) is not int or data["id"] != mal_id:
            return MalAnime(ProviderStatus.INVALID_SCHEMA, mal_id)
        return MalAnime(ProviderStatus.OK, mal_id, data)
