from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field, replace

from .domain import Release


_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_BASE32_32 = re.compile(r"^[a-z2-7]{32}$")


def canonical_btih(value: str) -> str | None:
    """Return a canonical 40-character hexadecimal BTIH, or None."""
    if not isinstance(value, str):
        return None
    raw = value.strip().lower()
    raw = raw.removeprefix("urn:btih:")
    if _HEX40.fullmatch(raw):
        return raw
    if _BASE32_32.fullmatch(raw):
        try:
            decoded = base64.b32decode(raw.upper())
        except (ValueError, binascii.Error):
            return None
        if len(decoded) == 20:
            return decoded.hex()
    return None


def _title_key(title: str) -> str:
    value = unicodedata.normalize("NFKC", title).casefold()
    value = re.sub(r"[^\w]+", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _fingerprint(release: Release) -> tuple:
    resolved_keys = tuple(sorted([
        (
            key.season_number,
            key.episode_type.value,
            key.episode_number,
            key.absolute_number,
        )
        for key in release.resolved_episode_keys
    ], key=repr))
    file_manifest = tuple(sorted([
        (
            item.path,
            item.size_bytes,
            item.season_number,
            item.episode_type.value,
            item.episode_number,
            item.absolute_number,
        )
        for item in release.files
    ], key=repr))
    return (
        release.anime_identity,
        _title_key(release.title),
        release.size_bytes,
        release.release_kind.value,
        release.season_number,
        release.episode_type.value,
        tuple(sorted({repr(episode) for episode in (release.episodes or [])})),
        release.is_batch,
        resolved_keys,
        file_manifest,
    )

@dataclass(slots=True)
class DeduplicationReport:
    releases: list[Release]
    input_count: int
    duplicate_count: int
    conflicts: list[str] = field(default_factory=list)
    conflict_details: list[dict] = field(default_factory=list)


def _conflict_snapshot(release: Release) -> dict:
    """Return safe, source-attributed metadata for a BTIH conflict."""
    safe_provider_ids = {
        key: value for key, value in (release.provider_ids or {}).items()
        if isinstance(value, (str, int, float, bool)) or value is None
    }
    return {
        "provider": release.provider,
        "title": release.title,
        "size_bytes": release.size_bytes,
        "anime_identity": release.anime_identity,
        "release_kind": release.release_kind.value,
        "season": release.season_number,
        "episode_type": release.episode_type.value,
        "episodes": list(release.episodes or []),
        "is_batch": release.is_batch,
        "seeders": release.seeders,
        "page_url": release.page_url if isinstance(release.page_url, str) and release.page_url.startswith("https://") else "",
        "provider_ids": safe_provider_ids,
    }


def _declared_batch(release: Release) -> bool | None:
    """Return an explicit provider batch flag, or None when it was not supplied."""
    raw = (release.external_ids or {}).get("raw")
    if not isinstance(raw, dict):
        return None
    for key in ("batch", "is_batch"):
        value = raw.get(key)
        if isinstance(value, bool):
            return value
    return None


def _complete_batch_manifest(release: Release) -> bool:
    """Accept a provider manifest only when count/bytes/offsets are self-consistent."""
    if not release.is_batch or not release.files:
        return False
    if not isinstance(release.size_bytes, int) or isinstance(release.size_bytes, bool) or release.size_bytes <= 0:
        return False
    if any(
        not isinstance(item.path, str) or not item.path.strip()
        or not isinstance(item.size_bytes, int) or isinstance(item.size_bytes, bool)
        or item.size_bytes <= 0
        for item in release.files
    ):
        return False
    if sum(item.size_bytes for item in release.files) != release.size_bytes:
        return False
    declared = (release.external_ids or {}).get("manifest_declared_file_count")
    if declared is not None and (
        not isinstance(declared, int) or isinstance(declared, bool)
        or declared <= 0 or declared != len(release.files)
    ):
        return False
    offsets = [item.offset_bytes for item in release.files]
    if any(value is not None for value in offsets):
        if any(not isinstance(value, int) or isinstance(value, bool) for value in offsets):
            return False
        expected = 0
        for item in release.files:
            if item.offset_bytes != expected:
                return False
            expected += item.size_bytes
    return True


def _promote_btih_manifest(target: Release, source: Release) -> None:
    """Copy a complete manifest only across an exact, non-conflicting BTIH match."""
    if (
        not target.is_batch
        or target.files
        or target.size_bytes != source.size_bytes
        or target.season_number is None
        or target.season_number != source.season_number
        or target.episode_type != source.episode_type
        or not _complete_batch_manifest(source)
    ):
        return
    target.files = [replace(item) for item in source.files]
    declared = (source.external_ids or {}).get("manifest_declared_file_count")
    if declared is not None:
        target.external_ids["manifest_declared_file_count"] = declared
    target.external_ids["manifest_source_provider"] = source.provider
    if source.external_ids.get("detail_enriched") is True:
        target.external_ids["detail_enriched"] = True


def _conflicting_fields(existing: Release, incoming: Release) -> list[str]:
    """Compare known facts; absence of metadata is not contradictory evidence."""
    fields: list[str] = []
    if existing.size_bytes > 0 and incoming.size_bytes > 0 and existing.size_bytes != incoming.size_bytes:
        fields.append("size_bytes")
    if existing.anime_identity and incoming.anime_identity and existing.anime_identity != incoming.anime_identity:
        fields.append("anime_identity")
    # The exact BTIH identifies the torrent. Release-kind disagreement is a
    # parser/source classification mismatch, not a second release; reconcile
    # it during provenance merge rather than splitting one hash into duplicates.
    if (existing.season_number is not None and incoming.season_number is not None
            and existing.season_number != incoming.season_number):
        fields.append("season_number")
    if (existing.episode_type.value != "UNKNOWN" and incoming.episode_type.value != "UNKNOWN"
            and existing.episode_type != incoming.episode_type):
        fields.append("episode_type")
    if existing.episodes and incoming.episodes and existing.episodes != incoming.episodes:
        fields.append("episodes")

    existing_batch = _declared_batch(existing)
    incoming_batch = _declared_batch(incoming)
    if existing_batch is not None and incoming_batch is not None and existing_batch != incoming_batch:
        fields.append("is_batch")

    if existing.resolved_episode_keys and incoming.resolved_episode_keys:
        if existing.resolved_episode_keys != incoming.resolved_episode_keys:
            fields.append("resolved_episode_keys")

    existing_manifest = _fingerprint(existing)[-1]
    incoming_manifest = _fingerprint(incoming)[-1]
    if existing_manifest and incoming_manifest and existing_manifest != incoming_manifest:
        fields.append("file_manifest")
    return fields

def deduplicate_releases(releases: list[Release]) -> DeduplicationReport:
    """Deduplicate conservatively and preserve provider/source provenance.

    Matching valid BTIH values are authoritative. Hashless records use an exact,
    provider-independent metadata fingerprint. Two different valid hashes are
    never collapsed, even when their titles are identical.
    """
    output: list[Release] = []
    by_hash: dict[str, Release] = {}
    by_fingerprint: dict[tuple, Release] = {}
    conflicts: list[str] = []
    conflict_details: list[dict] = []
    duplicates = 0

    for release in releases:
        digest = canonical_btih(release.info_hash)
        if digest:
            existing = by_hash.get(digest)
            if existing is not None:
                conflicting_fields = _conflicting_fields(existing, release)
                if conflicting_fields:
                    conflicts.append(
                        f"BTIH {digest}: conflicting {', '.join(conflicting_fields)}; kept separate"
                    )
                    conflict_details.append({
                        "info_hash": digest,
                        "conflicting_fields": conflicting_fields,
                        "kept_record": _conflict_snapshot(existing),
                        "separate_record": _conflict_snapshot(release),
                        "action": "kept_separate",
                    })
                    output.append(release)
                    continue
                _merge_provenance(existing, release, conflicts)
                # This branch is reached only for the same canonical BTIH and
                # after known metadata conflicts have been ruled out.
                _promote_btih_manifest(existing, release)
                duplicates += 1
                continue
            release.info_hash = digest
            by_hash[digest] = release
            output.append(release)
            continue

        key = _fingerprint(release)
        existing = by_fingerprint.get(key)
        if existing is not None:
            _merge_provenance(existing, release, conflicts)
            duplicates += 1
            continue
        by_fingerprint[key] = release
        output.append(release)

    return DeduplicationReport(
        output, len(releases), duplicates, conflicts, conflict_details
    )


def _merge_provenance(target: Release, source: Release, conflicts: list[str]) -> None:
    # Keep the most specific media classification observed for this exact BTIH.
    # A source that labels a Blu-ray torrent as OTHER must not create a duplicate.
    kind_priority = {"BLURAY": 0, "WEB": 1, "OTHER": 2}
    if kind_priority[source.release_kind.value] < kind_priority[target.release_kind.value]:
        target.release_kind = source.release_kind
    if target.seadex_state.value == "NONE":
        target.seadex_state = source.seadex_state
    elif source.seadex_state.value not in {"NONE", target.seadex_state.value}:
        conflicts.append(
            f"Release {target.info_hash or target.title!r}: conflicting SeaDex states "
            f"{target.seadex_state.value} and {source.seadex_state.value}; retained first verified state"
        )
    providers = set(target.source_providers or [target.provider])
    providers.update(source.source_providers or [source.provider])
    target.source_providers = sorted(providers)

    urls = set(target.source_urls or [])
    if target.page_url:
        urls.add(target.page_url)
    if source.page_url:
        urls.add(source.page_url)
    target.source_urls = sorted(urls)

    ids = dict(target.provider_ids or {})
    ids.update(source.provider_ids or {})
    for provider, value in (source.external_ids or {}).items():
        if value is not None:
            ids.setdefault(provider, value)
    target.provider_ids = ids
