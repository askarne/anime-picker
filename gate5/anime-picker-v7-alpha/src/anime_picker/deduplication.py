from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field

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
    duplicates = 0

    for release in releases:
        digest = canonical_btih(release.info_hash)
        if digest:
            existing = by_hash.get(digest)
            if existing is not None:
                if (
                    existing.size_bytes != release.size_bytes
                    or existing.anime_identity != release.anime_identity
                    or _fingerprint(existing)[3:] != _fingerprint(release)[3:]
                ):
                    conflicts.append(
                        f"BTIH {digest}: conflicting size, identity, or episode metadata; kept separate"
                    )
                    output.append(release)
                    continue
                _merge_provenance(existing, release, conflicts)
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

    return DeduplicationReport(output, len(releases), duplicates, conflicts)


def _merge_provenance(target: Release, source: Release, conflicts: list[str]) -> None:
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
