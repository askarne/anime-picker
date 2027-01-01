"""AniDB HTTP XML adapter with conservative identity mapping and episode parsing.

AniDB's HTTP API requires a registered client name/version and strict pacing.
This adapter intentionally implements only the read-only ``anime`` request.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
import time
import re
from typing import Callable
import xml.etree.ElementTree as ET

import httpx

from ..domain import EpisodeType, ExternalId, ProviderStatus
from .anilist import AniListCandidate
from .base import HttpProvider


@dataclass(frozen=True, slots=True)
class AniDBTitle:
    language: str
    kind: str
    text: str


@dataclass(frozen=True, slots=True)
class AniDBEpisode:
    anidb_episode_id: int
    episode_type: EpisodeType
    episode_type_code: int
    episode_number: int | None
    episode_number_raw: str
    air_date: date | None = None
    titles: tuple[AniDBTitle, ...] = ()
    updated: date | None = None
    absolute_number: int | None = None  # AniDB HTTP XML does not supply this field.


@dataclass(frozen=True, slots=True)
class AniDBRelatedAnime:
    anidb_id: int
    relation_type: str
    title: str


@dataclass(frozen=True, slots=True)
class AniDBAnime:
    anidb_id: int
    anime_type: str
    episode_count: int | None
    titles: tuple[AniDBTitle, ...]
    episodes: tuple[AniDBEpisode, ...]
    related_anime: tuple[AniDBRelatedAnime, ...] = ()
    start_date: date | None = None
    end_date: date | None = None
    raw_type: str = ""


@dataclass(frozen=True, slots=True)
class AniDBLookup:
    status: ProviderStatus
    anidb_id: int
    anime: AniDBAnime | None = None
    error: str | None = None
    retry_after_seconds: float | None = None
    warnings: tuple[str, ...] = ()
    cache_hit: bool = False
    mapping: AniDBIdentityMapping | None = None


@dataclass(frozen=True, slots=True)
class AniDBIdentityMapping:
    anilist_id: int
    anidb_id: int
    matched_namespace: str
    matched_value: str
    evidence: str


_KIND_MAP = {
    "tv series": "TV", "tv": "TV", "movie": "MOVIE",
    "ova": "OVA", "web": "ONA", "ona": "ONA", "special": "SPECIAL",
}


def _text(node: ET.Element | None) -> str:
    return (node.text or "").strip() if node is not None else ""


def _positive_int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        number = int(value.strip())
    except (ValueError, AttributeError):
        return None
    return number if number > 0 else None


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value.strip()) if value.strip() else None
    except ValueError:
        return None


def _titles(parent: ET.Element | None) -> tuple[AniDBTitle, ...]:
    if parent is None:
        return ()
    return tuple(
        AniDBTitle(language=item.get("lang", ""), kind=item.get("type", ""), text=_text(item))
        for item in parent.findall("title") if _text(item)
    )


def _parse_episode(node: ET.Element) -> AniDBEpisode | None:
    episode_id = _positive_int(node.get("id"))
    epno = node.find("epno")
    if episode_id is None or epno is None:
        return None
    try:
        type_code = int(epno.get("type", ""))
    except ValueError:
        return None
    raw_number = _text(epno)
    # AniDB type 1 is a regular episode; type 2 is a special.
    # Other codes (credits/trailers/parodies/etc.) are retained as UNKNOWN,
    # rather than silently folded into regular numbering.
    kind = {1: EpisodeType.TV, 2: EpisodeType.SPECIAL}.get(type_code, EpisodeType.UNKNOWN)
    number = _positive_int(raw_number)
    if number is None and type_code == 2:
        special = re.fullmatch(r"S([0-9]+)", raw_number, re.IGNORECASE)
        if special:
            number = _positive_int(special.group(1))
    return AniDBEpisode(
        anidb_episode_id=episode_id,
        episode_type=kind,
        episode_type_code=type_code,
        episode_number=number,
        episode_number_raw=raw_number,
        air_date=_parse_date(_text(node.find("airdate"))),
        titles=_titles(node),
        updated=_parse_date(node.get("update", "")),
    )


def parse_anime_xml(payload: bytes, *, max_bytes: int = 2_000_000) -> AniDBAnime:
    """Parse one AniDB anime XML response; reject malformed or unsafe-sized input."""
    if not payload or len(payload) > max_bytes:
        raise ValueError("AniDB XML payload is empty or exceeds the size limit")
    # ElementTree does not resolve external entities; reject DTD/entity declarations
    # explicitly as a further boundary for untrusted upstream XML.
    upper = payload[: min(len(payload), 65536)].upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValueError("DTD/entity declarations are not accepted")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise ValueError("Malformed AniDB XML") from exc
    if root.tag != "anime":
        error_text = _text(root)
        raise ValueError(error_text or "Expected AniDB <anime> root")
    anime_id = _positive_int(root.get("id"))
    if anime_id is None:
        raise ValueError("AniDB response has no valid anime ID")
    raw_type = _text(root.find("type"))
    anime_type = _KIND_MAP.get(raw_type.casefold(), "OTHER")
    count_text = _text(root.find("episodecount"))
    episode_count = _positive_int(count_text)
    episodes_node = root.find("episodes")
    episodes: list[AniDBEpisode] = []
    if episodes_node is not None:
        for node in episodes_node.findall("episode"):
            parsed = _parse_episode(node)
            if parsed is None:
                raise ValueError("Malformed AniDB episode record")
            episodes.append(parsed)
    episode_ids = [item.anidb_episode_id for item in episodes]
    if len(episode_ids) != len(set(episode_ids)):
        raise ValueError("Duplicate AniDB episode IDs")
    related: list[AniDBRelatedAnime] = []
    for node in root.findall("./relatedanime/anime"):
        related_id = _positive_int(node.get("id"))
        if related_id is None:
            raise ValueError("Malformed related anime ID")
        related.append(AniDBRelatedAnime(related_id, node.get("type", ""), _text(node)))
    return AniDBAnime(
        anidb_id=anime_id,
        anime_type=anime_type,
        episode_count=episode_count,
        titles=_titles(root.find("titles")),
        episodes=tuple(episodes),
        related_anime=tuple(related),
        start_date=_parse_date(_text(root.find("startdate"))),
        end_date=_parse_date(_text(root.find("enddate"))),
        raw_type=raw_type,
    )


def map_from_anidb_xml(candidate: AniListCandidate, payload: bytes) -> AniDBIdentityMapping | None:
    """Resolve via exact MAL resource ID; no title-similarity fallback is permitted.

    Resource type 2 is treated as the MyAnimeList mapping convention documented
    by established AniDB HTTP API client implementations; it is not an AniList ID.
    """
    mal_ids = [item.value for item in candidate.external_ids if item.namespace.casefold() == "mal"]
    if len(mal_ids) != 1:
        return None
    try:
        parsed_anime = parse_anime_xml(payload)
        root = ET.fromstring(payload)
    except (ET.ParseError, ValueError):
        return None
    anime_id = parsed_anime.anidb_id if root.tag == "anime" else None
    if anime_id is None:
        return None
    for resource in root.findall("./resources/resource"):
        if resource.get("type") != "2":
            continue
        for entity in resource.findall("externalentity"):
            for identifier in entity.findall("identifier"):
                if _text(identifier) == mal_ids[0]:
                    return AniDBIdentityMapping(
                        anilist_id=candidate.anilist_id,
                        anidb_id=anime_id,
                        matched_namespace="mal",
                        matched_value=mal_ids[0],
                        evidence="AniDB resource type 2 (MyAnimeList mapping convention) exact identifier match",
                    )
    return None


class AniDBProvider(HttpProvider):
    """Read-only AniDB HTTP XML client with global per-instance pacing and TTL cache."""

    name = "anidb"
    URL = "http://api.anidb.net:9001/httpapi"

    def __init__(self, client: httpx.AsyncClient | None = None, *, client_name: str,
                 client_version: int = 1, timeout: float = 12.0,
                 min_interval: float = 2.0, cache_ttl: float = 86400.0,
                 max_cache_entries: int = 256, clock: Callable[[], float] = time.monotonic,
                 sleeper: Callable[[float], object] = asyncio.sleep):
        if not client_name.strip():
            raise ValueError("AniDB requires a registered client_name")
        if isinstance(client_version, bool) or client_version < 1:
            raise ValueError("client_version must be a positive integer")
        if min_interval < 2.0:
            raise ValueError("AniDB HTTP requests must be at least 2 seconds apart")
        super().__init__(client, timeout)
        self.client_name = client_name.strip()
        self.client_version = client_version
        self.min_interval = min_interval
        self.cache_ttl = max(60.0, cache_ttl)
        self.max_cache_entries = max(1, max_cache_entries)
        self._clock = clock
        self._sleep = sleeper
        self._last_request: float | None = None
        self._pace_lock = asyncio.Lock()
        self._cache: dict[int, tuple[float, bytes]] = {}
        self._inflight: dict[int, asyncio.Task[tuple[ProviderStatus, bytes | None, str | None, float | None]]] = {}
        self._inflight_lock = asyncio.Lock()

    async def _pace(self) -> None:
        async with self._pace_lock:
            now = self._clock()
            wait = 0.0 if self._last_request is None else self.min_interval - (now - self._last_request)
            if wait > 0:
                await self._sleep(wait)
            self._last_request = self._clock()

    async def _fetch(self, anidb_id: int) -> tuple[ProviderStatus, bytes | None, str | None, float | None]:
        await self._pace()
        try:
            response = await self.client.get(self.URL, params={
                "request": "anime", "client": self.client_name,
                "clientver": str(self.client_version), "protover": "1", "aid": str(anidb_id),
            }, headers={"Accept": "application/xml, text/xml"})
            if response.status_code == 429:
                return ProviderStatus.RATE_LIMITED, None, "AniDB HTTP rate limit", self._retry_after(response)
            if response.status_code in (401, 403):
                return ProviderStatus.AUTH_REQUIRED, None, f"HTTP {response.status_code}", None
            if response.status_code >= 500:
                return ProviderStatus.UNAVAILABLE, None, f"HTTP {response.status_code}", None
            if response.status_code != 200:
                return ProviderStatus.ERROR, None, f"HTTP {response.status_code}", None
            body = response.content
            if len(body) > 2_000_000:
                return ProviderStatus.INVALID_SCHEMA, None, "AniDB response exceeds size limit", None
            # AniDB may return an <error> document with HTTP 200.
            try:
                root = ET.fromstring(body)
            except ET.ParseError:
                return ProviderStatus.INVALID_SCHEMA, None, "Malformed AniDB XML", None
            if root.tag != "anime":
                return ProviderStatus.ERROR, None, (_text(root) or "AniDB returned an error document")[:200], None
            return ProviderStatus.OK, body, None, None
        except httpx.TimeoutException:
            return ProviderStatus.UNAVAILABLE, None, "AniDB request timed out", None
        except httpx.HTTPError as exc:
            return ProviderStatus.UNAVAILABLE, None, type(exc).__name__, None

    async def get_anime(self, anidb_id: int, *, force_refresh: bool = False) -> AniDBLookup:
        if isinstance(anidb_id, bool) or not isinstance(anidb_id, int) or anidb_id <= 0:
            return AniDBLookup(ProviderStatus.ERROR, 0, error="anidb_id must be a positive integer")
        now = self._clock()
        cached = self._cache.get(anidb_id)
        if not force_refresh and cached and now - cached[0] < self.cache_ttl:
            try:
                return AniDBLookup(ProviderStatus.OK, anidb_id, parse_anime_xml(cached[1]), cache_hit=True)
            except ValueError:
                self._cache.pop(anidb_id, None)
        async with self._inflight_lock:
            task = self._inflight.get(anidb_id)
            if task is None:
                task = asyncio.create_task(self._fetch(anidb_id))
                self._inflight[anidb_id] = task
        try:
            status, body, error, retry_after = await task
        finally:
            async with self._inflight_lock:
                if self._inflight.get(anidb_id) is task and task.done():
                    self._inflight.pop(anidb_id, None)
        if status != ProviderStatus.OK or body is None:
            return AniDBLookup(status, anidb_id, error=error, retry_after_seconds=retry_after)
        try:
            anime = parse_anime_xml(body)
        except ValueError as exc:
            return AniDBLookup(ProviderStatus.INVALID_SCHEMA, anidb_id, error=str(exc))
        if anime.anidb_id != anidb_id:
            return AniDBLookup(ProviderStatus.INVALID_SCHEMA, anidb_id, error="AniDB response ID does not match request")
        self._cache[anidb_id] = (self._clock(), body)
        if len(self._cache) > self.max_cache_entries:
            oldest = min(self._cache, key=lambda key: self._cache[key][0])
            self._cache.pop(oldest, None)
        return AniDBLookup(ProviderStatus.OK, anidb_id, anime=anime)

    async def get_anime_for_candidate(self, candidate: AniListCandidate, anidb_id: int) -> AniDBLookup:
        """Fetch AniDB metadata and bind it only through an exact MAL resource ID."""
        lookup = await self.get_anime(anidb_id)
        if lookup.status != ProviderStatus.OK or lookup.anime is None:
            return lookup
        cached = self._cache.get(anidb_id)
        if cached is None:
            return AniDBLookup(
                ProviderStatus.INVALID_SCHEMA, anidb_id, anime=lookup.anime,
                error="AniDB XML payload is unavailable for identity verification.",
            )
        mapping = map_from_anidb_xml(candidate, cached[1])
        if mapping is None:
            return AniDBLookup(
                ProviderStatus.OK, anidb_id, anime=lookup.anime,
                warnings=("AniDB XML has no exact MAL resource mapping for the selected AniList candidate.",),
                cache_hit=lookup.cache_hit,
            )
        if mapping.anilist_id != candidate.anilist_id or mapping.anidb_id != anidb_id:
            return AniDBLookup(
                ProviderStatus.INVALID_SCHEMA, anidb_id, anime=lookup.anime,
                error="AniDB identity mapping does not match the requested candidate or anime ID.",
            )
        return AniDBLookup(
            ProviderStatus.OK, anidb_id, anime=lookup.anime,
            cache_hit=lookup.cache_hit, mapping=mapping,
        )
