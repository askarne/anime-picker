"""Optional MAL-derived episode metadata. Never treats titles as identity proof."""
from dataclasses import dataclass, field
import os
import httpx
from ..domain import ProviderStatus
from .base import HttpProvider

@dataclass
class JikanEpisodes:
    status: ProviderStatus
    mal_id: int
    episodes: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    retry_after_seconds: float | None = None

class JikanProvider(HttpProvider):
    name = "jikan"
    BASE = "https://api.jikan.moe/v4"

    def __init__(self, client=None, timeout: float = 10.0, *, base_url: str | None = None):
        super().__init__(client=client, timeout=timeout)
        configured = base_url or (os.getenv("JIKAN_BASE_URL") if self.name == "jikan" else None)
        self.base_url = (configured or self.BASE).rstrip("/")
        self._explicit_base = bool(configured)

    async def episodes(self, mal_id: int, *, max_pages: int = 8) -> JikanEpisodes:
        if isinstance(mal_id, bool) or not isinstance(mal_id, int) or mal_id <= 0:
            raise ValueError("A positive MAL anime ID is required")
        if self.name == "jikan" and not self._explicit_base:
            return JikanEpisodes(ProviderStatus.DISABLED, mal_id,
                warnings=["Public Jikan API discontinued; configure JIKAN_BASE_URL for a self-hosted endpoint or use Tenrai."])
        if not 1 <= max_pages <= 20:
            raise ValueError("max_pages must be between 1 and 20")
        rows, seen = [], set()
        for page in range(1, max_pages + 1):
            try:
                response = await self.client.get(f"{self.base_url}/anime/{mal_id}/episodes", params={"page": page})
                if response.status_code == 429:
                    return JikanEpisodes(ProviderStatus.PARTIAL if rows else ProviderStatus.RATE_LIMITED,
                        mal_id, rows, ["Metadata provider rate limited"], self._retry_after(response))
                if response.status_code in (401, 403):
                    return JikanEpisodes(ProviderStatus.PARTIAL if rows else ProviderStatus.AUTH_REQUIRED,
                        mal_id, rows, ["Metadata provider access denied"])
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                return JikanEpisodes(ProviderStatus.PARTIAL if rows else ProviderStatus.UNAVAILABLE,
                    mal_id, rows, ["Metadata provider request failed"])
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list) or not isinstance(payload.get("pagination"), dict):
                return JikanEpisodes(ProviderStatus.PARTIAL if rows else ProviderStatus.INVALID_SCHEMA,
                    mal_id, rows, ["Invalid episode response"])
            more = payload["pagination"].get("has_next_page")
            if not isinstance(more, bool):
                return JikanEpisodes(ProviderStatus.PARTIAL if rows else ProviderStatus.INVALID_SCHEMA,
                    mal_id, rows, ["Missing pagination flag"])
            for row in payload["data"]:
                if not isinstance(row, dict):
                    return JikanEpisodes(ProviderStatus.PARTIAL if rows else ProviderStatus.INVALID_SCHEMA,
                        mal_id, rows, ["Invalid episode row"])
                number = row.get("mal_id")
                if isinstance(number, bool) or not isinstance(number, int) or number <= 0 or number in seen:
                    return JikanEpisodes(ProviderStatus.PARTIAL if rows else ProviderStatus.INVALID_SCHEMA,
                        mal_id, rows, ["Invalid or duplicate episode number"])
                seen.add(number)
                rows.append({k: row.get(k) for k in ("mal_id", "title", "title_japanese", "aired", "filler", "recap")})
            if not more:
                return JikanEpisodes(ProviderStatus.OK if rows else ProviderStatus.EMPTY, mal_id, rows)
        return JikanEpisodes(ProviderStatus.PARTIAL, mal_id, rows, ["Episode pagination limit reached"])
