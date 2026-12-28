from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from ..domain import ExternalId, ProviderStatus
from .base import HttpProvider


@dataclass(frozen=True, slots=True)
class AniListTitle:
    romaji: str = ""
    english: str = ""
    native: str = ""
    user_preferred: str = ""


@dataclass(frozen=True, slots=True)
class AniListRelation:
    relation_type: str
    anilist_id: int
    media_type: str
    format: str
    title: AniListTitle


@dataclass(frozen=True, slots=True)
class AniListCandidate:
    anilist_id: int
    external_ids: tuple[ExternalId, ...]
    title: AniListTitle
    synonyms: tuple[str, ...] = ()
    format: str = ""
    status: str = ""
    season_year: int | None = None
    episodes: int | None = None
    country_of_origin: str = ""
    relations: tuple[AniListRelation, ...] = ()
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AniListLookup:
    status: ProviderStatus
    query: str
    candidates: list[AniListCandidate] = field(default_factory=list)
    error: str | None = None
    retry_after_seconds: float | None = None
    warnings: list[str] = field(default_factory=list)


_SEARCH_QUERY = """
query AnimePickerSearch($search: String!, $page: Int!, $perPage: Int!) {
  Page(page: $page, perPage: $perPage) {
    media(search: $search, type: ANIME, isAdult: false, sort: [SEARCH_MATCH, POPULARITY_DESC]) {
      id
      idMal
      title { romaji english native userPreferred }
      synonyms
      format
      status
      seasonYear
      episodes
      countryOfOrigin
      relations {
        edges {
          relationType
          node {
            id
            type
            format
            title { romaji english native userPreferred }
          }
        }
      }
    }
  }
}
"""


class AniListProvider(HttpProvider):
    """AniList GraphQL search adapter. Search results are candidates, never auto-selected."""

    name = "anilist"
    URL = "https://graphql.anilist.co"

    @staticmethod
    def _title(value: Any) -> AniListTitle | None:
        if not isinstance(value, dict):
            return None
        return AniListTitle(
            romaji=str(value.get("romaji") or ""),
            english=str(value.get("english") or ""),
            native=str(value.get("native") or ""),
            user_preferred=str(value.get("userPreferred") or ""),
        )

    @classmethod
    def _candidate(cls, row: Any) -> AniListCandidate | None:
        if not isinstance(row, dict):
            return None
        raw_id = row.get("id")
        if isinstance(raw_id, bool):
            return None
        try:
            anilist_id = int(raw_id)
        except (TypeError, ValueError):
            return None
        if anilist_id <= 0:
            return None
        title = cls._title(row.get("title"))
        if title is None:
            return None

        external_ids = [ExternalId("anilist", str(anilist_id))]
        mal_id = row.get("idMal")
        if isinstance(mal_id, int) and not isinstance(mal_id, bool) and mal_id > 0:
            external_ids.append(ExternalId("mal", str(mal_id)))

        raw_synonyms = row.get("synonyms", [])
        if not isinstance(raw_synonyms, list) or any(not isinstance(x, str) for x in raw_synonyms):
            return None

        relations: list[AniListRelation] = []
        raw_relations = row.get("relations") or {}
        if not isinstance(raw_relations, dict):
            return None
        edges = raw_relations.get("edges", [])
        if not isinstance(edges, list):
            return None
        for edge in edges:
            if not isinstance(edge, dict) or not isinstance(edge.get("node"), dict):
                return None
            node = edge["node"]
            try:
                relation_id = int(node.get("id"))
            except (TypeError, ValueError):
                return None
            relation_title = cls._title(node.get("title"))
            if relation_id <= 0 or relation_title is None:
                return None
            relations.append(AniListRelation(
                relation_type=str(edge.get("relationType") or ""),
                anilist_id=relation_id,
                media_type=str(node.get("type") or ""),
                format=str(node.get("format") or ""),
                title=relation_title,
            ))

        season_year = row.get("seasonYear")
        episodes = row.get("episodes")
        if season_year is not None and (not isinstance(season_year, int) or isinstance(season_year, bool)):
            return None
        if episodes is not None and (not isinstance(episodes, int) or isinstance(episodes, bool)):
            return None
        return AniListCandidate(
            anilist_id=anilist_id,
            external_ids=tuple(external_ids),
            title=title,
            synonyms=tuple(raw_synonyms),
            format=str(row.get("format") or ""),
            status=str(row.get("status") or ""),
            season_year=season_year,
            episodes=episodes,
            country_of_origin=str(row.get("countryOfOrigin") or ""),
            relations=tuple(relations),
            raw=dict(row),
        )

    async def search(self, query: str, *, page: int = 1, per_page: int = 10) -> AniListLookup:
        safe_query = (query or "").strip()[:100]
        if not safe_query:
            return AniListLookup(ProviderStatus.ERROR, safe_query, error="query must not be empty")
        page = min(max(int(page), 1), 50)
        per_page = min(max(int(per_page), 1), 25)
        try:
            response = await self.client.post(
                self.URL,
                json={
                    "query": _SEARCH_QUERY,
                    "variables": {"search": safe_query, "page": page, "perPage": per_page},
                },
                headers={"Accept": "application/json", "Content-Type": "application/json"},
            )
            if response.status_code == 429:
                return AniListLookup(ProviderStatus.RATE_LIMITED, safe_query,
                                     retry_after_seconds=self._retry_after(response))
            if response.status_code in (401, 403):
                return AniListLookup(ProviderStatus.AUTH_REQUIRED, safe_query, error=f"HTTP {response.status_code}")
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            return AniListLookup(ProviderStatus.UNAVAILABLE, safe_query, error=f"HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError) as exc:
            return AniListLookup(ProviderStatus.ERROR, safe_query, error=type(exc).__name__)

        if not isinstance(payload, dict):
            return AniListLookup(ProviderStatus.INVALID_SCHEMA, safe_query, error="Expected GraphQL object")
        if payload.get("errors"):
            errors = payload["errors"]
            if not isinstance(errors, list):
                return AniListLookup(ProviderStatus.INVALID_SCHEMA, safe_query, error="Malformed GraphQL errors")
            # GraphQL may return partial data alongside errors; retain valid candidates and warn.
            warning = "AniList returned GraphQL errors with partial data"
        else:
            warning = ""
        data = payload.get("data")
        page_data = data.get("Page") if isinstance(data, dict) else None
        rows = page_data.get("media") if isinstance(page_data, dict) else None
        if not isinstance(rows, list):
            return AniListLookup(ProviderStatus.INVALID_SCHEMA, safe_query, error="Expected data.Page.media array")
        candidates: list[AniListCandidate] = []
        for row in rows:
            candidate = self._candidate(row)
            if candidate is None:
                return AniListLookup(ProviderStatus.INVALID_SCHEMA, safe_query,
                                     error="Malformed AniList media candidate")
            candidates.append(candidate)
        status = ProviderStatus.PARTIAL if warning and candidates else (
            ProviderStatus.ERROR if warning else (ProviderStatus.OK if candidates else ProviderStatus.EMPTY)
        )
        return AniListLookup(status, safe_query, candidates=candidates,
                             warnings=[warning] if warning else [])
