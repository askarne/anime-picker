from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from ..domain import ProviderStatus, SeaDexState
from .base import HttpProvider


@dataclass(frozen=True, slots=True)
class SeaDexTorrent:
    """SeaDex curation metadata for one torrent; not a download guarantee."""

    record_id: str
    release_group: str = ""
    tracker: str = ""
    url: str = ""
    info_hash: str = ""
    size_bytes: int = 0
    is_best: bool | None = None
    dual_audio: bool | None = None
    files: tuple[dict[str, Any], ...] = ()
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def state(self) -> SeaDexState:
        if self.is_best is True:
            return SeaDexState.BEST
        if self.is_best is False:
            return SeaDexState.ALT
        return SeaDexState.NONE

    @property
    def downloadable_magnet(self) -> str:
        # SeaDex uses <redacted> for private torrents. Do not fabricate a hash.
        value = self.info_hash.strip().lower()
        if len(value) == 40 and all(char in "0123456789abcdef" for char in value):
            return f"magnet:?xt=urn:btih:{value}"
        return ""


@dataclass(frozen=True, slots=True)
class SeaDexEntry:
    record_id: str
    anilist_id: int
    torrents: tuple[SeaDexTorrent, ...] = ()
    raw: dict[str, Any] = field(default_factory=dict)
    # Entry-level editorial metadata is distinct from torrent-level BEST/ALT.
    # SeaDex renders theoreticalBest as an Unmuxed/Best card, not as a torrent.
    theoretical_best: str = ""
    incomplete: bool = False
    notes: str = ""


@dataclass(slots=True)
class SeaDexLookup:
    status: ProviderStatus
    anilist_id: int
    entries: list[SeaDexEntry] = field(default_factory=list)
    error: str | None = None
    retry_after_seconds: float | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def torrents(self) -> list[SeaDexTorrent]:
        return [torrent for entry in self.entries for torrent in entry.torrents]


class SeaDexProvider(HttpProvider):
    """Read-only SeaDex PocketBase adapter using AniList ID + `trs` expansion.

    The request shape follows the publicly documented SeaDex lookup pattern:
    entries filtered by `alID`, with the `trs` relation expanded. Torrent
    records remain distinct from Anime Picker's normalized Release model.
    """

    name = "seadex"
    BASE = "https://seadex.moe/api/collections/entries/records"

    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 10.0,
                 per_page: int = 20):
        super().__init__(client=client, timeout=timeout)
        self.per_page = min(max(int(per_page), 1), 100)

    @staticmethod
    def _optional_bool(row: dict[str, Any], key: str) -> bool | None:
        if key not in row:
            return None
        value = row[key]
        return value if isinstance(value, bool) else None

    @staticmethod
    def _optional_text(row: dict[str, Any], key: str) -> str | None:
        if key not in row or row[key] is None:
            return ""
        value = row[key]
        return value if isinstance(value, str) else None

    @staticmethod
    def _nonnegative_integer(value: Any) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value >= 0 else None
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        return None

    @staticmethod
    def _parse_torrent(row: Any) -> SeaDexTorrent | None:
        if not isinstance(row, dict):
            return None
        record_id = row.get("id")
        if isinstance(record_id, bool) or not isinstance(record_id, (str, int)) or not str(record_id).strip():
            return None
        for key in ("isBest", "dualAudio"):
            if key in row and not isinstance(row[key], bool):
                return None
        release_group = SeaDexProvider._optional_text(row, "releaseGroup")
        tracker = SeaDexProvider._optional_text(row, "tracker")
        url = SeaDexProvider._optional_text(row, "url")
        info_hash = SeaDexProvider._optional_text(row, "infoHash")
        if None in (release_group, tracker, url, info_hash):
            return None

        raw_files = row.get("files", [])
        if raw_files is None:
            raw_files = []
        if not isinstance(raw_files, list):
            return None
        normalized_files: list[dict[str, Any]] = []
        lengths: list[int] = []
        for item in raw_files:
            if not isinstance(item, dict):
                return None
            name = item.get("name") or item.get("filename") or item.get("path")
            length = SeaDexProvider._nonnegative_integer(item.get("length"))
            if not isinstance(name, str) or not name.strip() or length is None or length <= 0:
                return None
            normalized_files.append(dict(item))
            lengths.append(length)
        files = tuple(normalized_files)

        raw_size = row.get("size")
        if raw_size is None:
            size = 0
        else:
            parsed_size = SeaDexProvider._nonnegative_integer(raw_size)
            if parsed_size is None:
                return None
            size = parsed_size
        # SeaDex may omit the aggregate size; derive it only from validated file lengths.
        if size <= 0:
            size = sum(lengths)
        return SeaDexTorrent(
            record_id=str(record_id),
            release_group=release_group,
            tracker=tracker,
            url=url,
            info_hash=info_hash,
            size_bytes=size,
            is_best=SeaDexProvider._optional_bool(row, "isBest"),
            dual_audio=SeaDexProvider._optional_bool(row, "dualAudio"),
            files=files,
            raw=dict(row),
        )

    @classmethod
    def _parse_entries(cls, payload: Any, requested_anilist_id: int) -> list[SeaDexEntry] | None:
        if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
            return None
        entries: list[SeaDexEntry] = []
        for row in payload["items"]:
            if not isinstance(row, dict):
                return None
            record_id = row.get("id")
            if isinstance(record_id, bool) or not isinstance(record_id, (str, int)) or not str(record_id).strip():
                return None
            raw_anilist_id = row.get("alID")
            if isinstance(raw_anilist_id, bool):
                return None
            if isinstance(raw_anilist_id, int):
                anilist_id = raw_anilist_id
            elif isinstance(raw_anilist_id, str) and raw_anilist_id.strip().isdigit():
                anilist_id = int(raw_anilist_id.strip())
            else:
                return None
            if anilist_id <= 0 or anilist_id != requested_anilist_id:
                # A mismatched record is a schema/contract violation, not a match.
                return None
            theoretical_best = row.get("theoreticalBest", "")
            incomplete = row.get("incomplete", False)
            notes = row.get("notes", "")
            if not isinstance(theoretical_best, str):
                return None
            if not isinstance(incomplete, bool):
                return None
            if not isinstance(notes, str):
                return None
            expanded = row.get("expand")
            if not isinstance(expanded, dict) or "trs" not in expanded:
                return None
            raw_torrents = expanded.get("trs")
            if raw_torrents is None:
                raw_torrents = []
            if isinstance(raw_torrents, dict):
                raw_torrents = [raw_torrents]
            if not isinstance(raw_torrents, list):
                return None
            torrents: list[SeaDexTorrent] = []
            for raw_torrent in raw_torrents:
                torrent = cls._parse_torrent(raw_torrent)
                if torrent is None:
                    return None
                torrents.append(torrent)
            entries.append(SeaDexEntry(
                str(record_id),
                anilist_id,
                tuple(torrents),
                dict(row),
                theoretical_best=theoretical_best,
                incomplete=incomplete,
                notes=notes,
            ))
        return entries

    async def lookup(self, anilist_id: int) -> SeaDexLookup:
        if isinstance(anilist_id, bool):
            return SeaDexLookup(ProviderStatus.ERROR, 0, error="anilist_id must be a positive integer")
        try:
            anilist_id = int(anilist_id)
        except (TypeError, ValueError):
            return SeaDexLookup(ProviderStatus.ERROR, 0, error="anilist_id must be a positive integer")
        if anilist_id <= 0:
            return SeaDexLookup(ProviderStatus.ERROR, 0, error="anilist_id must be a positive integer")

        try:
            response = await self.client.get(
                self.BASE,
                params={
                    "page": 1,
                    "perPage": self.per_page,
                    "filter": f"alID={anilist_id}",
                    "expand": "trs",
                    "skipTotal": "true",
                },
            )
            if response.status_code == 429:
                return SeaDexLookup(ProviderStatus.RATE_LIMITED, anilist_id,
                                    retry_after_seconds=self._retry_after(response))
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPStatusError as exc:
            return SeaDexLookup(ProviderStatus.UNAVAILABLE, anilist_id,
                                error=f"HTTP {exc.response.status_code}")
        except (httpx.HTTPError, ValueError) as exc:
            return SeaDexLookup(ProviderStatus.ERROR, anilist_id, error=type(exc).__name__)

        entries = self._parse_entries(payload, anilist_id)
        if entries is None:
            return SeaDexLookup(ProviderStatus.INVALID_SCHEMA, anilist_id,
                                error="Unexpected SeaDex entries/trs response schema")
        if not entries:
            return SeaDexLookup(ProviderStatus.EMPTY, anilist_id)
        return SeaDexLookup(ProviderStatus.OK, anilist_id, entries=entries)

    async def search(self, query: str, **options: Any) -> SeaDexLookup:
        anilist_id = options.get("anilist_id")
        if anilist_id is None:
            return SeaDexLookup(ProviderStatus.ERROR, 0,
                                error="SeaDex lookup requires a verified anilist_id; title search is not implemented.")
        return await self.lookup(anilist_id)
