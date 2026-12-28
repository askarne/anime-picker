"""Conservative episode resolution over explicitly linked AniDB metadata.

No title-based identity inference or implicit season/absolute-number conversion.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .domain import EpisodeKey, EpisodeType
from .identity import AnimeIdentity
from .providers.anidb import AniDBAnime, AniDBEpisode, AniDBIdentityMapping


class EpisodeResolutionStatus(StrEnum):
    RESOLVED = "RESOLVED"
    AMBIGUOUS = "AMBIGUOUS"
    NO_MATCH = "NO_MATCH"
    UNVERIFIED_IDENTITY = "UNVERIFIED_IDENTITY"
    INVALID_QUERY = "INVALID_QUERY"


@dataclass(frozen=True, slots=True)
class EpisodeQuery:
    anime_identity: str
    episode_type: EpisodeType
    episode_number: int | None = None
    season_number: int | None = None
    absolute_number: int | None = None
    anidb_episode_id: int | None = None


@dataclass(frozen=True, slots=True)
class EpisodeBinding:
    """An explicit, independently verified numbering assignment.

    A season or absolute number is never inferred from AniDB episode order.
    """
    anidb_episode_id: int
    season_number: int | None = None
    absolute_number: int | None = None
    evidence: str = ""


@dataclass(frozen=True, slots=True)
class EpisodeCandidate:
    key: EpisodeKey
    episode: AniDBEpisode
    evidence: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EpisodeResolution:
    status: EpisodeResolutionStatus
    candidates: tuple[EpisodeCandidate, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def resolved(self) -> EpisodeCandidate | None:
        return self.candidates[0] if self.status == EpisodeResolutionStatus.RESOLVED else None


def _positive(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class EpisodeResolver:
    """Resolve only within one confirmed identity and one linked AniDB record."""

    def resolve(self, identity: AnimeIdentity, mapping: AniDBIdentityMapping,
                anime: AniDBAnime, query: EpisodeQuery, *,
                bindings: tuple[EpisodeBinding, ...] = ()) -> EpisodeResolution:
        status = EpisodeResolutionStatus
        if (not query.anime_identity or query.anime_identity != identity.identity_key
                or mapping.anidb_id != anime.anidb_id
                or mapping.matched_namespace.casefold() != "mal"
                or not mapping.evidence.strip()):
            return EpisodeResolution(status.UNVERIFIED_IDENTITY, warnings=("Identity or mapping mismatch.",))
        ids = {item.namespace.casefold(): item.value for item in identity.external_ids}
        if (ids.get("anilist") != str(mapping.anilist_id)
                or ids.get("mal") != mapping.matched_value
                or not mapping.matched_value
                or ("anidb" in ids and ids["anidb"] != str(anime.anidb_id))):
            return EpisodeResolution(status.UNVERIFIED_IDENTITY, warnings=("External IDs do not match.",))
        if (not isinstance(query.episode_type, EpisodeType) or query.episode_type == EpisodeType.UNKNOWN
                or not any(v is not None for v in (query.episode_number, query.absolute_number, query.anidb_episode_id))
                or any(v is not None and not _positive(v) for v in
                       (query.episode_number, query.season_number, query.absolute_number, query.anidb_episode_id))):
            return EpisodeResolution(status.INVALID_QUERY)
        episode_ids = {ep.anidb_episode_id for ep in anime.episodes}
        if len(episode_ids) != len(anime.episodes):
            return EpisodeResolution(status.UNVERIFIED_IDENTITY, warnings=("Duplicate source episode IDs.",))
        by_id: dict[int, EpisodeBinding] = {}
        for binding in bindings:
            if (not _positive(binding.anidb_episode_id) or binding.anidb_episode_id not in episode_ids
                    or binding.anidb_episode_id in by_id or not binding.evidence.strip()
                    or any(v is not None and not _positive(v) for v in
                           (binding.season_number, binding.absolute_number))):
                return EpisodeResolution(status.INVALID_QUERY, warnings=("Invalid or duplicate episode binding.",))
            by_id[binding.anidb_episode_id] = binding
        matches = []
        for ep in anime.episodes:
            # AniDB type 1 means a regular episode within this anime record,
            # not necessarily a TV episode. Preserve the source episode unchanged.
            kind = ep.episode_type
            if kind == EpisodeType.TV and anime.anime_type in {"OVA", "ONA", "MOVIE"}:
                kind = EpisodeType(anime.anime_type)
            if kind != query.episode_type:
                continue
            binding = by_id.get(ep.anidb_episode_id)
            season = binding.season_number if binding else None
            absolute = binding.absolute_number if binding else ep.absolute_number
            if query.season_number is not None and season != query.season_number:
                continue
            if query.episode_number is not None and ep.episode_number != query.episode_number:
                continue
            if query.absolute_number is not None and absolute != query.absolute_number:
                continue
            if query.anidb_episode_id is not None and ep.anidb_episode_id != query.anidb_episode_id:
                continue
            evidence = ["AniDB episode ID and type", "exact MAL identity mapping"]
            if binding:
                evidence.append(binding.evidence)
            key = EpisodeKey(identity.identity_key, season, kind, ep.episode_number, absolute)
            matches.append(EpisodeCandidate(key, ep, tuple(evidence)))
        matches.sort(key=lambda c: c.episode.anidb_episode_id)
        if not matches:
            return EpisodeResolution(status.NO_MATCH)
        if len(matches) > 1:
            return EpisodeResolution(status.AMBIGUOUS, tuple(matches), ("Multiple source episodes match.",))
        return EpisodeResolution(status.RESOLVED, tuple(matches))
