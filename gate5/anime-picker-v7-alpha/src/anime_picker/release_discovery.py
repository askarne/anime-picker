"""Gate 6 integration helpers for confirmed identity and Gate 5 episode bindings."""
from __future__ import annotations

from collections.abc import Iterable
import math
from .domain import EpisodeKey, EpisodeType, ProviderResult, Release
from .ranking import build_ranked_report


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
