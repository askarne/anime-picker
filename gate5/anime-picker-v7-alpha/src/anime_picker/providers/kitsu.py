"""Read-only Kitsu anime crosswalk; mapping evidence, not release proof."""
from dataclasses import dataclass, field
import httpx
from ..domain import ProviderStatus
from .base import HttpProvider

@dataclass
class KitsuMapping:
    status: ProviderStatus
    anilist_id: int
    kitsu_id: str | None = None
    mal_id: str | None = None
    anidb_id: str | None = None
    warnings: list[str] = field(default_factory=list)

class KitsuProvider(HttpProvider):
    name = "kitsu"
    BASE = "https://kitsu.io/api/edge"

    async def resolve(self, anilist_id: int) -> KitsuMapping:
        if isinstance(anilist_id, bool) or not isinstance(anilist_id, int) or anilist_id <= 0:
            raise ValueError("positive AniList anime ID required")
        try:
            response = await self.client.get(self.BASE + "/mappings", params={
                "filter[externalSite]": "anilist/anime", "filter[externalId]": str(anilist_id),
                "include": "item", "page[limit]": "20"},
                headers={"Accept": "application/vnd.api+json"})
            if response.status_code == 429:
                return KitsuMapping(ProviderStatus.RATE_LIMITED, anilist_id, warnings=["Kitsu rate limited"])
            if response.status_code in (401, 403):
                return KitsuMapping(ProviderStatus.AUTH_REQUIRED, anilist_id)
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return KitsuMapping(ProviderStatus.UNAVAILABLE, anilist_id)
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            return KitsuMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
        if isinstance(payload.get("links"), dict) and payload["links"].get("next"):
            return KitsuMapping(ProviderStatus.PARTIAL, anilist_id, warnings=["Mapping results truncated"])
        ids = set()
        for row in payload["data"]:
            if not isinstance(row, dict):
                return KitsuMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
            attrs = row.get("attributes") or {}
            rel = (row.get("relationships") or {}).get("item") or {}
            item = rel.get("data") or {}
            if not isinstance(attrs, dict) or not isinstance(item, dict):
                return KitsuMapping(ProviderStatus.INVALID_SCHEMA, anilist_id)
            if attrs.get("externalSite") != "anilist/anime" or str(attrs.get("externalId")) != str(anilist_id):
                continue
            if item.get("type") == "anime" and str(item.get("id", "")).isdigit():
                ids.add(str(item["id"]))
        if len(ids) != 1:
            return KitsuMapping(ProviderStatus.EMPTY if not ids else ProviderStatus.PARTIAL, anilist_id,
                                warnings=[] if not ids else ["Conflicting Kitsu anime IDs"])
        kid = ids.pop()
        try:
            response = await self.client.get(f"{self.BASE}/anime/{kid}/mappings",
                headers={"Accept": "application/vnd.api+json"})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return KitsuMapping(ProviderStatus.PARTIAL, anilist_id, kid, warnings=["Kitsu crosswalk unavailable"])
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            return KitsuMapping(ProviderStatus.PARTIAL, anilist_id, kid, warnings=["Invalid mapping schema"])
        if isinstance(payload.get("links"), dict) and payload["links"].get("next"):
            return KitsuMapping(ProviderStatus.PARTIAL, anilist_id, kid, warnings=["Incomplete mappings"])
        values = {}
        for row in payload["data"]:
            attrs = row.get("attributes") if isinstance(row, dict) else None
            if not isinstance(attrs, dict):
                return KitsuMapping(ProviderStatus.PARTIAL, anilist_id, kid, warnings=["Invalid mapping row"])
            site, value = attrs.get("externalSite"), str(attrs.get("externalId") or "")
            if site in ("anilist/anime", "myanimelist/anime", "anidb") and value.isdigit():
                values.setdefault(site, set()).add(value)
        if values.get("anilist/anime") != {str(anilist_id)} or any(len(v) > 1 for v in values.values()):
            return KitsuMapping(ProviderStatus.PARTIAL, anilist_id, kid, warnings=["Conflicting or missing reverse mapping"])
        return KitsuMapping(ProviderStatus.OK, anilist_id, kid,
            next(iter(values.get("myanimelist/anime", ())), None), next(iter(values.get("anidb", ())), None))
