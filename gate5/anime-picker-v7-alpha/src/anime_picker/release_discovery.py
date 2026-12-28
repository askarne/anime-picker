"""Gate 6 integration helpers for confirmed identity and Gate 5 episode bindings."""
from __future__ import annotations

from collections.abc import Iterable
import math
from .domain import EpisodeKey, EpisodeType, ProviderResult, ProviderStatus, Release
from .ranking import build_ranked_report, _is_non_episode_extra
from .deduplication import canonical_btih
from .providers.normalization import normalize_file_entry


def bind_episode_key(
    release: Release,
    key: EpisodeKey,
    *,
    confidence: float = 1.0,
    evidence: str = "Episode Resolver",
) -> None:
    """Attach a Gate 5 resolved key to one non-batch release.

    Identity must already have been explicitly confirmed upstream. This helper
    never infers or assigns anime identity.
    """
    if release.is_batch:
        raise ValueError("Use bind_batch_file_key for batch file mappings")
    confidence_value = _bounded_confidence(confidence)
    _validate_key(release, key)
    if release.episodes and key.episode_number is not None and key.episode_number not in release.episodes:
        raise ValueError("Resolved episode number conflicts with parsed release episodes")
    release.resolved_episode_keys = [
        existing for existing in release.resolved_episode_keys if existing != key
    ] + [key]
    if release.season_number is None:
        release.season_number = key.season_number
    if release.episode_type == EpisodeType.UNKNOWN:
        release.episode_type = key.episode_type
    release.external_ids.setdefault("episode_resolution", {})
    release.external_ids["episode_resolution"][str(key.episode_number or key.absolute_number)] = {
        "confidence": confidence_value,
        "evidence": evidence,
        "season": key.season_number,
        "episode_type": key.episode_type.value,
        "episode": key.episode_number,
        "absolute_number": key.absolute_number,
    }


def bind_batch_file_key(
    release: Release,
    file_index: int,
    key: EpisodeKey,
    *,
    confidence: float = 1.0,
    evidence: str = "Episode Resolver",
) -> None:
    """Attach a Gate 5 resolved key to one file inside a batch release."""
    if not release.is_batch:
        raise ValueError("Release is not a batch")
    if not isinstance(file_index, int) or isinstance(file_index, bool) or not 0 <= file_index < len(release.files):
        raise IndexError("Batch file index is out of range")
    confidence_value = _bounded_confidence(confidence)
    _validate_key(release, key)
    item = release.files[file_index]
    if item.season_number is not None and key.season_number != item.season_number:
        raise ValueError("Resolved season conflicts with batch file season")
    if item.episode_number is not None and key.episode_number != item.episode_number:
        raise ValueError("Resolved episode conflicts with batch file episode")
    if item.absolute_number is not None and key.absolute_number != item.absolute_number:
        raise ValueError("Resolved absolute number conflicts with batch file absolute number")
    if item.episode_type != EpisodeType.UNKNOWN and item.episode_type != key.episode_type:
        raise ValueError("Resolved episode type conflicts with batch file type")
    item.season_number = key.season_number
    item.episode_type = key.episode_type
    item.episode_number = key.episode_number
    item.absolute_number = key.absolute_number
    item.confidence = confidence_value
    item.evidence = evidence



def resolve_batch_manifest(
    release: Release,
    identity: object,
    mapping: object,
    anime: object,
    resolver: object,
    *,
    bindings: tuple[object, ...] = (),
) -> list[dict[str, object]]:
    """Resolve episode-bearing batch filenames through the Gate 5 resolver.

    This bridge parses conservative, common episode filename styles using
    the explicitly selected season plus the independently confirmed
    AnimeIdentity/AniDB mapping. It never associates provider episode-ID
    arrays with files by position. OP/ED assets remain unbound.
    """
    from .episode_resolver import (
        EpisodeBinding, EpisodeQuery, EpisodeResolutionStatus,
    )

    if not release.is_batch:
        raise ValueError("Release is not a batch")
    if not release.anime_identity or getattr(identity, "identity_key", None) != release.anime_identity:
        raise ValueError("Episode resolver identity does not match the confirmed release identity")
    if not isinstance(bindings, tuple) or any(not isinstance(item, EpisodeBinding) for item in bindings):
        raise TypeError("bindings must be a tuple of EpisodeBinding values")

    outcomes: list[dict[str, object]] = []

    for index, item in enumerate(release.files):
        basename = item.path.replace("\\", "/").rsplit("/", 1)[-1]
        if _is_non_episode_extra(item.path):
            outcomes.append({"file_index": index, "status": "NON_EPISODE_EXTRA"})
            continue
        episode_number, parse_status = _parse_manifest_episode(
            basename, expected_season=release.season_number
        )
        if parse_status:
            outcomes.append({"file_index": index, "status": parse_status})
            continue
        if episode_number is None:
            outcomes.append({"file_index": index, "status": "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"})
            continue
        season_number = release.season_number

        result = resolver.resolve(
            identity,
            mapping,
            anime,
            EpisodeQuery(
                anime_identity=release.anime_identity,
                episode_type=EpisodeType.TV,
                episode_number=episode_number,
                season_number=season_number,
            ),
            bindings=bindings,
        )
        if result.status != EpisodeResolutionStatus.RESOLVED or result.resolved is None:
            outcomes.append({
                "file_index": index,
                "status": result.status.value,
                "warnings": list(result.warnings),
            })
            continue

        candidate = result.resolved
        try:
            bind_batch_file_key(
                release,
                index,
                candidate.key,
                confidence=1.0,
                evidence="Gate 5 EpisodeResolver: " + "; ".join(candidate.evidence),
            )
        except ValueError as exc:
            outcomes.append({
                "file_index": index,
                "status": "BINDING_REJECTED",
                "reason": str(exc),
            })
            continue
        outcomes.append({
            "file_index": index,
            "status": "RESOLVED",
            "anidb_episode_id": candidate.episode.anidb_episode_id,
            "season": candidate.key.season_number,
            "episode": candidate.key.episode_number,
        })
    return outcomes



def _parse_manifest_episode(
    basename: str, *, expected_season: int | None
) -> tuple[int | None, str | None]:
    """Parse common per-file episode naming styles conservatively.

    The selected season is already identity-confirmed by the caller. This
    helper never infers anime identity or assigns a season from file order.
    """
    import re

    if expected_season is None:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    stem = basename.rsplit(".", 1)[0]

    explicit = list(re.finditer(
        r"(?i)(?<![A-Z0-9])S(?P<season>\d{1,2})[ ._-]*E(?P<episode>\d{1,3})(?!\d)",
        stem,
    ))
    if len(explicit) > 1:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    if explicit:
        match = explicit[0]
        if int(match.group("season")) != expected_season:
            return None, "FILENAME_SEASON_MISMATCH"
        return int(match.group("episode")), None

    season_tokens = list(re.finditer(
        r"(?i)(?<![A-Z0-9])S(?P<season>\d{1,2})(?![A-Z0-9])", stem
    ))
    if len(season_tokens) > 1:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    if season_tokens and int(season_tokens[0].group("season")) != expected_season:
        return None, "FILENAME_SEASON_MISMATCH"

    words = list(re.finditer(
        r"(?i)\b(?:episode|ep)\s*0*(?P<episode>\d{1,3})(?!\d)", stem
    ))
    if len(words) > 1:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    if words:
        return int(words[0].group("episode")), None

    # Covers "S2 - 01v2" while excluding the season token itself.
    if season_tokens:
        after_season = stem[season_tokens[0].end():]
        scoped = re.match(
            r"(?i)^[ ._-]+(?:EP[ ._-]*)?0*(?P<episode>\d{1,3})(?:v\d+)?(?!\d)",
            after_season,
        )
        if scoped:
            return int(scoped.group("episode")), None

    candidates = []
    for match in re.finditer(
        r"(?i)(?<![A-Z0-9])0*(?P<number>\d{1,3})(?:v\d+)?(?!\d)(?!\s*(?:p|bit|fps|hz|ch))",
        stem,
    ):
        number = int(match.group("number"))
        if 0 < number <= 500:
            candidates.append(number)
    if len(candidates) == 1:
        return candidates[0], None
    return None, None

def _parse_manifest_episode(
    basename: str, *, expected_season: int | None
) -> tuple[int | None, str | None]:
    """Parse common episode filename styles without inferring a season."""
    import re

    if expected_season is None:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    stem = basename.rsplit(".", 1)[0]

    explicit = list(re.finditer(
        r"(?i)(?<![A-Z0-9])S(?P<season>\d{1,2})[ ._-]*E(?P<episode>\d{1,3})(?!\d)",
        stem,
    ))
    if len(explicit) > 1:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    if explicit:
        match = explicit[0]
        if int(match.group("season")) != expected_season:
            return None, "FILENAME_SEASON_MISMATCH"
        return int(match.group("episode")), None

    season_tokens = list(re.finditer(
        r"(?i)(?<![A-Z0-9])S(?P<season>\d{1,2})(?![A-Z0-9])", stem
    ))
    if len(season_tokens) > 1:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    if season_tokens and int(season_tokens[0].group("season")) != expected_season:
        return None, "FILENAME_SEASON_MISMATCH"

    words = list(re.finditer(
        r"(?i)\b(?:episode|ep)\s*0*(?P<episode>\d{1,3})(?!\d)", stem
    ))
    if len(words) > 1:
        return None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME"
    if words:
        return int(words[0].group("episode")), None

    # Handles "S2 - 01v2" without treating the season number as an episode.
    if season_tokens:
        after_season = stem[season_tokens[0].end():]
        scoped = re.match(
            r"(?i)^[ ._-]+(?:EP[ ._-]*)?0*(?P<episode>\d{1,3})(?:v\d+)?(?!\d)",
            after_season,
        )
        if scoped:
            return int(scoped.group("episode")), None

    # Accept a lone plausible number; reject metadata and ambiguous numbering.
    candidates = []
    for match in re.finditer(
        r"(?i)(?<![A-Z0-9])0*(?P<number>\d{1,3})(?:v\d+)?(?!\d)",
        stem,
    ):
        number = int(match.group("number"))
        tail = stem[match.end():]
        if 0 < number <= 500 and not re.match(
            r"(?i)\s*(?:p|bit|fps|hz|ch)\b", tail
        ):
            candidates.append(number)
    if len(candidates) == 1:
        return candidates[0], None
    return None, None


def _bounded_confidence(value: float) -> float:
    try:
        confidence = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("confidence must be a finite number between 0 and 1") from exc
    if not math.isfinite(confidence):
        raise ValueError("confidence must be a finite number between 0 and 1")
    return max(0.0, min(1.0, confidence))


def _validate_key(release: Release, key: EpisodeKey) -> None:
    if not release.anime_identity or key.anime_identity != release.anime_identity:
        raise ValueError("Episode key identity does not match the confirmed release identity")
    if key.episode_type == EpisodeType.UNKNOWN:
        raise ValueError("Unknown episode type cannot be bound as resolved")
    if key.episode_number is None and key.absolute_number is None:
        raise ValueError("Resolved episode key must contain an episode or absolute number")
    for value in (key.season_number, key.episode_number, key.absolute_number):
        if value is not None and (
            not isinstance(value, int) or isinstance(value, bool) or value <= 0
        ):
            raise ValueError("Resolved episode key numbers must be positive integers")
    if release.season_number is not None and key.season_number is not None:
        if release.season_number != key.season_number:
            raise ValueError("Resolved season conflicts with release season")
    if release.episode_type != EpisodeType.UNKNOWN and release.episode_type != key.episode_type:
        raise ValueError("Resolved episode type conflicts with release type")



def apply_seadex_lookup(
    releases: Iterable[Release], lookup: object, *, anime_identity: str
) -> list[str]:
    """Attach SeaDex curation only by exact, valid BTIH match.

    This does not infer anime identity and does not match by title, group, or URL.
    Private/redacted hashes cannot be joined. Conflicting SeaDex states for one
    hash are left unapplied and returned as diagnostics.
    """
    if not anime_identity:
        raise ValueError("anime_identity must be a verified, non-empty identity")
    # SeaDex is queried by AniList ID. Bind that lookup to the canonical
    # identity key as well as to each release; otherwise a successful lookup
    # for another anime could accidentally enrich a release with a colliding BTIH.
    prefix, separator, raw_anilist_id = anime_identity.partition(":")
    lookup_anilist_id = getattr(lookup, "anilist_id", None)
    if (
        prefix.casefold() != "anilist"
        or not separator
        or not raw_anilist_id.isdigit()
        or int(raw_anilist_id) <= 0
        or isinstance(lookup_anilist_id, bool)
        or not isinstance(lookup_anilist_id, int)
        or lookup_anilist_id != int(raw_anilist_id)
    ):
        return ["SeaDex lookup AniList ID does not match the confirmed anime identity; no curation metadata applied"]
    if getattr(lookup, "status", None) != ProviderStatus.OK:
        return ["SeaDex lookup was not successful; no curation metadata applied"]
    torrents = getattr(lookup, "torrents", None)
    if not isinstance(torrents, list):
        raise TypeError("lookup must expose a list-valued torrents property")
    by_hash: dict[str, list[tuple[object, object]]] = {}
    for torrent in torrents:
        info_hash = canonical_btih(getattr(torrent, "info_hash", ""))
        if not info_hash:
            continue
        by_hash.setdefault(info_hash, []).append((torrent, getattr(torrent, "state", None)))

    warnings: list[str] = []
    for release in releases:
        if release.anime_identity != anime_identity:
            continue
        info_hash = canonical_btih(release.info_hash)
        if not info_hash or info_hash not in by_hash:
            continue
        matches = by_hash[info_hash]
        states = {state for _, state in matches if state is not None}
        if len(states) != 1:
            warnings.append(f"SeaDex conflicting curation states for BTIH {info_hash}; designation not applied")
            continue
        state = next(iter(states))
        release.seadex_state = state
        if not release.files:
            # Duplicate SeaDex rows for one BTIH may carry repeated or
            # inconsistent detail. Never choose an arbitrary manifest.
            candidates = []
            for torrent, _ in matches:
                raw_files = getattr(torrent, "files", ())
                if isinstance(raw_files, (list, tuple)) and raw_files:
                    normalized = [normalize_file_entry(item) for item in raw_files]
                    signature = tuple(
                        (
                            item.path, item.size_bytes, item.season_number,
                            item.episode_type.value, item.episode_number,
                            item.absolute_number, item.offset_bytes,
                        )
                        for item in normalized
                    )
                    candidates.append((torrent, normalized, signature))
            manifest_signatures = {item[2] for item in candidates}
            sizes = {
                size for torrent, _ in matches
                if (size := getattr(torrent, "size_bytes", 0)) > 0
            }
            if len(manifest_signatures) > 1 or len(sizes) > 1:
                warnings.append(
                    f"SeaDex conflicting file manifests or sizes for BTIH {info_hash}; file metadata not applied"
                )
                continue
            if candidates:
                release.files = candidates[0][1]
                release.external_ids["seadex_file_manifest"] = True
    return warnings

def build_discovery_report(
    provider_results: Iterable[ProviderResult] | dict[str, ProviderResult] | object,
    *,
    anime_identity: str,
    season_number: int | None = None,
) -> dict:
    """Combine provider outcomes and their releases into the Gate 6 report."""
    if hasattr(provider_results, "providers"):
        results = list(provider_results.providers.values())
    elif isinstance(provider_results, dict):
        results = list(provider_results.values())
    else:
        results = list(provider_results)
    releases = [release for result in results for release in result.items]
    return build_ranked_report(
        releases,
        anime_identity=anime_identity,
        season_number=season_number,
        provider_results=results,
    )
