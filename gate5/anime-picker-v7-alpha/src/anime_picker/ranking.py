from __future__ import annotations

from collections import defaultdict
from urllib.parse import parse_qs, urlparse
import math
import re
from typing import Iterable

from .deduplication import canonical_btih, deduplicate_releases
from .episode_choices import episode_choices
from .domain import EpisodeKey, ProviderResult, Release, ReleaseKind, SeaDexState



def _public_magnet(release: Release) -> str:
    """Expose a normalized magnet only when its BTIH agrees with the release hash."""
    magnet = release.magnet.strip() if isinstance(release.magnet, str) else ""
    if not magnet.startswith("magnet:?"):
        return ""
    try:
        values = parse_qs(urlparse(magnet).query).get("xt", [])
    except ValueError:
        return ""
    hashes = [canonical_btih(value) for value in values if value.lower().startswith("urn:btih:")]
    hashes = [value for value in hashes if value]
    if not hashes:
        return ""
    expected = canonical_btih(release.info_hash) if release.info_hash else None
    if expected and any(value != expected for value in hashes):
        return ""
    return magnet


def _public_provider_ids(release: Release) -> dict:
    # Never serialize the raw provider payload: it may contain magnet/private_magnet,
    # tracker credentials, or other fields that are not part of the public report.
    safe_external_keys = {
        "raw_episode_ids",
        "raw_media_id",
        "detail_enriched",
        "episode_resolution",
        "seadex_file_manifest",
        "manifest_declared_file_count",
        "manifest_source_provider",
        # Resolver outcomes are generated locally from verified IDs and file
        # paths; expose them so every non-resolution is diagnosable via API.
        "episode_resolution_outcomes",
        "batch_classification_evidence",
    }
    safe_external = {
        key: value for key, value in release.external_ids.items()
        if key in safe_external_keys
    }
    return {**safe_external, **dict(release.provider_ids)}



def _release_season(release: Release) -> int | None:
    """Return source season when present, otherwise the explicit search context."""
    return (
        release.season_number
        if release.season_number is not None
        else release.effective_season_number
    )


def _public(release: Release, *, explanation: str | None = None) -> dict:
    result = {
        "provider": release.provider,
        "source_providers": list(release.source_providers or [release.provider]),
        "title": release.title,
        "release_kind": release.release_kind.value,
        "season": _release_season(release),
        "provider_season": release.season_number,
        "episode_type": release.episode_type.value,
        "episodes": list(release.episodes),
        "size_bytes": release.size_bytes,
        "seadex_state": release.seadex_state.value,
        "info_hash": release.info_hash,
        "page_url": release.page_url,
        "source_urls": list(release.source_urls or ([release.page_url] if release.page_url else [])),
        "magnet": _public_magnet(release),
        "torrent_file_url": release.torrent_file_url,
        "provider_ids": _public_provider_ids(release),
        "is_batch": release.is_batch,
        "resolved_episode_keys": [
            {
                "anime_identity": key.anime_identity,
                "season": key.season_number,
                "episode_type": key.episode_type.value,
                "episode": key.episode_number,
                "absolute_number": key.absolute_number,
            }
            for key in release.resolved_episode_keys
        ],
        "files": [
            {
                "path": item.path,
                "size_bytes": item.size_bytes,
                "offset_bytes": item.offset_bytes,
                "season": item.season_number,
                "episode_type": item.episode_type.value,
                "episode": item.episode_number,
                "absolute_number": item.absolute_number,
                "confidence": item.confidence,
                "evidence": item.evidence,
            }
            for item in release.files
        ],
    }
    if explanation is not None:
        result["ranking_explanation"] = explanation
    return result


def _positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _valid_target_release(release: Release, anime_identity: str) -> tuple[bool, str | None]:
    if release.anime_identity != anime_identity:
        return False, "identity_missing" if release.anime_identity is None else "identity_mismatch"
    if not _positive_int(release.size_bytes):
        return False, "invalid_size"
    if release.season_number is not None and not _positive_int(release.season_number):
        return False, "invalid_season_number"
    if release.effective_season_number is not None and not _positive_int(release.effective_season_number):
        return False, "invalid_effective_season_number"
    if any(not _positive_int(ep) for ep in release.episodes):
        return False, "invalid_episode_number"
    for key in release.resolved_episode_keys:
        if key.anime_identity != anime_identity:
            return False, "resolved_episode_identity_mismatch"
        if key.episode_type.value == "UNKNOWN" or (
            key.episode_number is None and key.absolute_number is None
        ):
            return False, "invalid_resolved_episode_key"
        if any(value is not None and not _positive_int(value) for value in (
            key.season_number, key.episode_number, key.absolute_number
        )):
            return False, "invalid_resolved_episode_key"
    if release.is_batch and any(not _positive_int(item.size_bytes) for item in release.files):
        return False, "invalid_batch_file_size"
    if release.is_batch and any(
        isinstance(item.confidence, bool)
        or not isinstance(item.confidence, (int, float))
        or not math.isfinite(float(item.confidence))
        or not 0.0 <= item.confidence <= 1.0
        for item in release.files
    ):
        return False, "invalid_batch_file_confidence"
    return True, None


def _is_non_episode_extra(path: str) -> bool:
    """Recognize extras by directory as well as conventional OP/ED filenames."""
    normalized = path.replace(chr(92), "/")
    parts = [part.strip().casefold() for part in normalized.split("/") if part.strip()]
    extra_dirs = {
        "extra", "extras", "bonus", "bonus features", "featurettes",
        "behind the scenes", "trailers", "samples",
    }
    if any(part in extra_dirs for part in parts[:-1]):
        return True
    name = parts[-1] if parts else ""
    tokens = set(re.findall(r"[a-z]+", name))
    return bool(tokens & {"ncop", "nced", "op", "ed", "opening", "ending", "creditless"})


def _manifest_integrity_status(release: Release) -> str | None:
    files = release.files
    declared_count = release.external_ids.get("manifest_declared_file_count")
    if declared_count is not None:
        if not _positive_int(declared_count):
            return "invalid_manifest_declared_file_count"
        if declared_count != len(files):
            return "incomplete_manifest_file_count"
    if sum(item.size_bytes for item in files) != release.size_bytes:
        return "manifest_size_mismatch"
    offsets = [item.offset_bytes for item in files]
    if any(offset is not None for offset in offsets):
        if any(offset is None for offset in offsets):
            return "incomplete_manifest_offsets"
        expected_offset = 0
        for item in files:
            if item.offset_bytes != expected_offset:
                return "noncontiguous_manifest_offsets"
            expected_offset += item.size_bytes
    return None


def _batch_season_status(release: Release) -> tuple[bool, str]:
    if not release.is_batch:
        return False, "not_batch"
    season_number = _release_season(release)
    if season_number is None:
        return False, "unknown_batch_season"
    if not release.files:
        return False, "missing_batch_file_manifest"
    if any(not _positive_int(item.size_bytes) for item in release.files):
        return False, "invalid_batch_file_size"
    integrity_error = _manifest_integrity_status(release)
    if integrity_error:
        return False, integrity_error

    episode_files = [item for item in release.files if not _is_non_episode_extra(item.path)]
    if not episode_files:
        return False, "missing_episode_files"
    seasons = {item.season_number for item in episode_files}
    if None in seasons:
        return False, "unresolved_batch_file_season"
    if seasons != {season_number}:
        return False, "multi_season_or_mismatched_batch"
    if any(item.episode_type.value == "UNKNOWN" or
           (item.episode_number is None and item.absolute_number is None) for item in episode_files):
        return False, "unresolved_batch_file_episode"
    if any(item.confidence <= 0.0 for item in episode_files):
        return False, "unconfirmed_batch_file_episode_mapping"

    # A manifest must not map two distinct files to the same resolved episode.
    # Compare the complete key (season/type/episode/absolute) so specials and
    # alternate numbering systems cannot silently collide with TV episodes.
    episode_keys = [
        (
            item.season_number,
            item.episode_type,
            ("episode", item.episode_number)
            if item.episode_number is not None
            else ("absolute", item.absolute_number),
        )
        for item in episode_files
    ]
    if len(episode_keys) != len(set(episode_keys)):
        return False, "duplicate_batch_file_episode_mapping"

    episode_types = {item.episode_type for item in episode_files}
    if len(episode_types) != 1:
        return False, "mixed_batch_episode_types"

    return True, "single_season_batch"


def _best_rank(release: Release) -> tuple:
    # SeaDex quality state is primary; file size is only a late tie-breaker.
    seadex_rank = {
        SeaDexState.BEST: 0,
        SeaDexState.ALT: 1,
        SeaDexState.NONE: 2,
        SeaDexState.UNMUXED: 3,
    }[release.seadex_state]
    kind_rank = {
        ReleaseKind.BLURAY: 0,
        ReleaseKind.WEB: 1,
        ReleaseKind.OTHER: 2,
    }[release.release_kind]
    return (
        seadex_rank,
        kind_rank,
        release.size_bytes,
        release.title.casefold(),
        release.provider.casefold(),
        release.info_hash,
    )


def _best_explanation(release: Release) -> str:
    state = release.seadex_state.value
    kind = release.release_kind.value
    if release.seadex_state == SeaDexState.BEST:
        quality = "SeaDex BEST quality designation"
    elif release.seadex_state == SeaDexState.ALT:
        quality = "SeaDex ALT alternative designation"
    elif release.seadex_state == SeaDexState.UNMUXED:
        quality = "SeaDex UNMUXED; requires processing and is not ready-to-play"
    else:
        quality = "no verified SeaDex quality designation"
    return (
        f"{quality}; release kind={kind}; "
        f"size_bytes={release.size_bytes}; SeaDex state={state}"
    )


def build_ranked_report(
    releases: list[Release],
    *,
    anime_identity: str,
    season_number: int | None = None,
    provider_results: Iterable[ProviderResult] | None = None,
) -> dict:
    """Build a strict identity-scoped, deduplicated and explainable report."""
    dedup = deduplicate_releases(releases)
    eligible: list[Release] = []
    rejected: dict[str, int] = defaultdict(int)
    for release in dedup.releases:
        valid, reason = _valid_target_release(release, anime_identity)
        if valid:
            eligible.append(release)
        else:
            rejected[reason or "invalid"] += 1

    pools: dict[EpisodeKey, list[Release]] = defaultdict(list)
    for release in eligible:
        if release.is_batch:
            continue
        if release.resolved_episode_keys:
            keys = release.resolved_episode_keys
        elif len(release.episodes) == 1 and release.episode_type.value != "UNKNOWN":
            fallback = release.episode_key(release.episodes[0])
            keys = [fallback] if fallback is not None else []
        else:
            keys = []
        for key in keys:
            if key.anime_identity != anime_identity:
                continue
            if season_number is not None and key.season_number != season_number:
                continue
            if key.episode_number is None and key.absolute_number is None:
                continue
            pools[key].append(release)

    smallest_web: dict[str, dict] = {}
    for key, pool in sorted(
        pools.items(),
        key=lambda item: (
            item[0].season_number if item[0].season_number is not None else -1,
            item[0].episode_type.value,
            item[0].episode_number if item[0].episode_number is not None else -1,
            item[0].absolute_number if item[0].absolute_number is not None else -1,
        ),
    ):
        web = [release for release in pool if release.release_kind == ReleaseKind.WEB]
        if not web:
            continue
        ordered = sorted(web, key=lambda release: (
            release.size_bytes, release.title.casefold(), release.provider.casefold(),
        ))
        winner = ordered[0]
        bucket_key = f"{key.season_number}:{key.episode_type.value}:{key.episode_number}"
        if key.absolute_number is not None:
            bucket_key += f":abs{key.absolute_number}"
        smallest_web[bucket_key] = {
            "smallest": _public(winner),
            "alternatives": [_public(item) for item in ordered[1:]],
            "rule": "WEB only; exact anime/season/type/episode key; raw bytes",
        }

    batch_rejections: dict[str, int] = defaultdict(int)
    eligible_bd_batches: list[Release] = []
    for release in eligible:
        if release.release_kind != ReleaseKind.BLURAY or not release.is_batch:
            continue
        if season_number is not None and _release_season(release) != season_number:
            batch_rejections["season_mismatch"] += 1
            continue
        valid_batch, reason = _batch_season_status(release)
        if valid_batch:
            eligible_bd_batches.append(release)
        else:
            batch_rejections[reason] += 1

    bd_by_season: dict[int, list[Release]] = defaultdict(list)
    for release in eligible_bd_batches:
        release_season = _release_season(release)
        if release_season is not None:
            bd_by_season[release_season].append(release)
    smallest_bd_by_season = {
        str(season): _public(min(items, key=lambda release: (
            release.size_bytes, release.title.casefold(), release.provider.casefold()
        )))
        for season, items in sorted(bd_by_season.items())
    }
    # Do not compare batches from different seasons as if they covered the same media.
    if season_number is not None:
        smallest_bd = min(eligible_bd_batches, key=lambda release: (
            release.size_bytes, release.title.casefold(), release.provider.casefold()
        ), default=None)
    elif len(bd_by_season) == 1:
        only_season = next(iter(bd_by_season))
        smallest_bd = min(bd_by_season[only_season], key=lambda release: (
            release.size_bytes, release.title.casefold(), release.provider.casefold()
        ))
    else:
        smallest_bd = None

    ranked = sorted(eligible, key=_best_rank)[:25]
    best_overall = [
        _public(release, explanation=_best_explanation(release))
        for release in ranked
    ]

    provider_diagnostics = []
    for result in provider_results or ():
        provider_diagnostics.append({
            "provider": result.provider,
            "status": result.status.value,
            "received": len(result.items),
            "error": result.error,
            "retry_after_seconds": result.retry_after_seconds,
            "warnings": list(result.warnings),
        })

    release_kind_counts = {
        kind.value: sum(1 for item in dedup.releases if item.release_kind == kind)
        for kind in ReleaseKind
    }
    eligible_kind_counts = {
        kind.value: sum(1 for item in eligible if item.release_kind == kind)
        for kind in ReleaseKind
    }
    provider_release_kind_counts: dict[str, dict[str, int]] = {}
    for item in dedup.releases:
        counts = provider_release_kind_counts.setdefault(
            item.provider, {kind.value: 0 for kind in ReleaseKind}
        )
        counts[item.release_kind.value] += 1
    bluray_identity_rejections = sum(
        1 for item in dedup.releases
        if item.release_kind == ReleaseKind.BLURAY and item not in eligible
    )
    bluray_non_batch = sum(
        1 for item in eligible
        if item.release_kind == ReleaseKind.BLURAY and not item.is_batch
    )

    return {
        "anime_identity": anime_identity,
        "episode_choices": episode_choices(eligible, anime_identity, season_number),
        "bluray_batches": [_public(item) for item in sorted(
            eligible_bd_batches,
            key=lambda release: (
                _release_season(release) or 0,
                release.size_bytes,
                release.title.casefold(),
                release.provider.casefold(),
            ),
        )],
        "smallest_web_per_episode": smallest_web,
        "smallest_bluray_batch": _public(smallest_bd) if smallest_bd else None,
        "smallest_bluray_batch_by_season": smallest_bd_by_season,
        "best_overall": best_overall,
        "diagnostics": {
            "input_candidates": len(releases),
            "after_deduplication": len(dedup.releases),
            "deduplicated_candidates": dedup.duplicate_count,
            "eligible_candidates": len(eligible),
            "release_kind_counts": release_kind_counts,
            "eligible_release_kind_counts": eligible_kind_counts,
            "provider_release_kind_counts": provider_release_kind_counts,
            "bluray_diagnostics": {
                "received_after_deduplication": release_kind_counts[ReleaseKind.BLURAY.value],
                "eligible_identity_and_metadata": eligible_kind_counts[ReleaseKind.BLURAY.value],
                "rejected_identity_or_metadata": bluray_identity_rejections,
                "eligible_non_batch_releases": bluray_non_batch,
                "batch_candidates": sum(1 for item in eligible if item.release_kind == ReleaseKind.BLURAY and item.is_batch),
                "accepted_batch_candidates": len(eligible_bd_batches),
                "batch_rejections": dict(batch_rejections),
            },
            "rejected_candidates": dict(rejected),
            "batch_rejections": dict(batch_rejections),
            "deduplication_conflicts": list(dedup.conflicts),
            "deduplication_conflict_details": list(dedup.conflict_details),
            "provider_results": provider_diagnostics,
            # PARTIAL means usable results were returned with warnings; it is
            # degraded coverage, not an operational provider failure.
            "provider_failure_present": any(
                item["status"] in {
                    "RATE_LIMITED", "AUTH_REQUIRED", "UNAVAILABLE",
                    "INVALID_SCHEMA", "ERROR",
                }
                for item in provider_diagnostics
            ),
            "provider_partial_present": any(
                item["status"] == "PARTIAL" for item in provider_diagnostics
            ),
            "seadex_state_counts": {
                state.value: sum(1 for release in eligible if release.seadex_state == state)
                for state in SeaDexState
            },
            "unresolved_batch_files": sum(
                1 for release in eligible if release.is_batch
                for item in release.files
                if not _is_non_episode_extra(item.path) and (
                    item.season_number is None or
                    (item.episode_number is None and item.absolute_number is None)
                )
            ),
        },
        "warnings": [
            "Only releases with an exact matching anime identity are eligible.",
            "Unknown or multi-season batch manifests are excluded from the Blu-ray batch winner.",
            "SeaDex UNMUXED is retained but labelled as requiring processing.",
            "File size is a tie-breaker after SeaDex state and release kind, not a quality proxy.",
        ],
    }
