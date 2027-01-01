from __future__ import annotations
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class EpisodeType(StrEnum):
    TV = "TV"
    SPECIAL = "SPECIAL"
    OVA = "OVA"
    ONA = "ONA"
    MOVIE = "MOVIE"
    UNKNOWN = "UNKNOWN"


class ReleaseKind(StrEnum):
    BLURAY = "BLURAY"
    WEB = "WEB"
    OTHER = "OTHER"


class SeaDexState(StrEnum):
    BEST = "BEST"
    ALT = "ALT"
    UNMUXED = "UNMUXED"
    NONE = "NONE"


class ProviderStatus(StrEnum):
    OK = "OK"
    EMPTY = "EMPTY"
    PARTIAL = "PARTIAL"
    RATE_LIMITED = "RATE_LIMITED"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    UNAVAILABLE = "UNAVAILABLE"
    DISABLED = "DISABLED"
    INVALID_SCHEMA = "INVALID_SCHEMA"
    ERROR = "ERROR"


@dataclass(frozen=True, slots=True)
class ExternalId:
    namespace: str
    value: str

    def __post_init__(self) -> None:
        if not self.namespace.strip() or not self.value.strip():
            raise ValueError("ExternalId namespace and value must be non-empty")


@dataclass(frozen=True, slots=True)
class EpisodeKey:
    anime_identity: str
    season_number: int | None
    episode_type: EpisodeType
    episode_number: int | None
    absolute_number: int | None = None

    @property
    def resolved(self) -> bool:
        return bool(self.anime_identity) and (self.episode_number is not None or self.absolute_number is not None)


@dataclass(slots=True)
class FileEntry:
    path: str
    size_bytes: int
    season_number: int | None = None
    episode_type: EpisodeType = EpisodeType.UNKNOWN
    episode_number: int | None = None
    absolute_number: int | None = None
    confidence: float = 0.0
    evidence: str = ""
    offset_bytes: int | None = None


@dataclass(slots=True)
class Release:
    provider: str
    title: str
    size_bytes: int
    release_kind: ReleaseKind = ReleaseKind.OTHER
    anime_identity: str | None = None
    season_number: int | None = None
    episode_type: EpisodeType = EpisodeType.UNKNOWN
    episodes: list[int] = field(default_factory=list)
    is_batch: bool = False
    seeders: int = 0
    leechers: int = 0
    info_hash: str = ""
    magnet: str = ""
    page_url: str = ""
    group: str = ""
    seadex_state: SeaDexState = SeaDexState.NONE
    files: list[FileEntry] = field(default_factory=list)
    external_ids: dict[str, Any] = field(default_factory=dict)
    source_providers: list[str] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    provider_ids: dict[str, Any] = field(default_factory=dict)
    resolved_episode_keys: list[EpisodeKey] = field(default_factory=list)
    torrent_file_url: str = ""
    # Search context is separate from the season asserted by the provider.
    # It may scope batch resolution without rewriting unknown source metadata.
    effective_season_number: int | None = None

    def episode_key(self, episode_number: int, *, absolute_number: int | None = None) -> EpisodeKey | None:
        if not self.anime_identity:
            return None
        return EpisodeKey(self.anime_identity, self.season_number,
                          self.episode_type, episode_number, absolute_number)


@dataclass(slots=True)
class ProviderResult:
    provider: str
    status: ProviderStatus
    items: list[Release] = field(default_factory=list)
    error: str | None = None
    retry_after_seconds: float | None = None
    request_duration_ms: int | None = None
    warnings: list[str] = field(default_factory=list)
    source_checked_at: str | None = None
