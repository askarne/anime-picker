from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field

from .domain import EpisodeType, Release, ReleaseKind


_HEX40 = re.compile(r"^[0-9a-f]{40}$")
_BASE32_32 = re.compile(r"^[a-z2-7]{32}$")


def canonical_btih(value: str) -> str | None:
    """Return a canonical 40-character hexadecimal BTIH, or None."""
    raw = (value or "").strip().lower()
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
    return (
        release.anime_identity,
        _title_key(release.title),
        release.size_bytes,
        release.release_kind.value,
        release.season_number,
        release.episode_type.value,
        tuple(sorted(set(release.episodes))),
        release.is_batch,
        tuple(sorted((key.season_number, key.episode_type.value, key.episode_number, key.absolute_number)
                     for key in release.resolved_episode_keys), key=repr)),
        tuple(sorted((item.path, item.size_bytes, item.season_number, item.episode_type.value,
                      item.episode_number, item.absolute_number) for item in release.files), key=repr)),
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
                if (existing.size_bytes != release.size_bytes or
                    existing.anime_identity != release.anime_identity or
                    _fingerprint(existing)[3:] != _fingerprint(release)[3:]):
                    conflicts.append(
                        f"BTIH {digest}: conflicting size, identity, or episode metadata; kept separate"
                    )
                    output.append(release)
                    continue
                _merge_provenance(existing, release)
                duplicates += 1
                continue
            release.info_hash = digest
            by_hash[digest] = release
            output.append(release)
            continue

        key = _fingerprint(release)
        existing = by_fingerprint.get(key)
        if existing is not None:
            _merge_provenance(existing, release)
            duplicates += 1
            continue
        by_fingerprint[key] = release
        output.append(release)

    return DeduplicationReport(output, len(releases), duplicates, conflicts)


def _merge_provenance(target: Release, source: Release) -> None:
    providers = set(getattr(target, "source_providers", []) or [target.provider])
    providers.update(getattr(source, "source_providers", []) or [source.provider])
    target.source_providers = sorted(providers)

    urls = set(getattr(target, "source_urls", []) or [])
    if target.page_url:
        urls.add(target.page_url)
    if source.page_url:
        urls.add(source.page_url)
    target.source_urls = sorted(urls)

    ids = dict(getattr(target, "provider_ids", {}) or {})
    ids.update(getattr(source, "provider_ids", {}) or {})
    for provider, value in (source.external_ids or {}).items():
        if value is not None:
            ids.setdefault(provider, value)
    target.provider_ids = ids
