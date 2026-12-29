from __future__ import annotations
from typing import Any
from urllib.parse import parse_qs, urlparse
from ..domain import EpisodeType, FileEntry, Release, ProviderResult, ProviderStatus
from ..classifier import parse_release_title
from ..deduplication import canonical_btih


def rows_from_payload(payload: Any, *, keys=("results", "items", "torrents", "data")) -> list[dict] | None:
    def validated(value: Any) -> list[dict] | None:
        if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
            return None
        return value

    if isinstance(payload, list):
        return validated(payload)
    if not isinstance(payload, dict):
        return None
    candidates = [payload]
    data = payload.get("data")
    if isinstance(data, dict):
        candidates.insert(0, data)
    for obj in candidates:
        for key in keys:
            if key in obj and isinstance(obj[key], list):
                return validated(obj[key])
    return None


def _coerce_integer(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _optional_positive_int(value: Any) -> int | None:
    number = _coerce_integer(value)
    return number if number is not None and number > 0 else None


def _optional_nonnegative_int(value: Any) -> int | None:
    number = _coerce_integer(value)
    return number if number is not None and number >= 0 else None


def _manifest_file_count(value: Any) -> int | Any | None:
    if value is None:
        return None
    parsed = _coerce_integer(value)
    # Providers sometimes use zero to mean "not supplied". A real manifest
    # containing files cannot have a declared count of zero; keep zero as
    # unknown rather than making an otherwise usable manifest fail integrity.
    if parsed == 0:
        return None
    # Preserve malformed and negative values so ranking rejects them instead
    # of silently treating invalid provider metadata as absent.
    return parsed if parsed is not None else value


_VIDEO_EXTENSIONS = {
    "mkv", "mp4", "m4v", "avi", "webm", "ts", "m2ts", "wmv", "mov", "flv",
}


def _has_multi_video_manifest(files: Any) -> bool:
    """Treat a manifest with multiple video assets as a batch even if its title omits 'batch'."""
    if not isinstance(files, list):
        return False
    video_count = 0
    for item in files:
        if isinstance(item, dict):
            path = str(item.get("path") or item.get("name") or item.get("filename") or "")
        else:
            path = str(item or "")
        suffix = path.replace(chr(92), "/").rsplit("/", 1)[-1].rsplit(".", 1)
        if len(suffix) == 2 and suffix[-1].casefold() in _VIDEO_EXTENSIONS:
            video_count += 1
            if video_count > 1:
                return True
    return False


def normalize_file_entry(value: Any) -> FileEntry:
    if not isinstance(value, dict):
        return FileEntry(path=str(value or ""), size_bytes=0)
    path = str(value.get("path") or value.get("name") or value.get("filename") or "")
    # NekoBT torrent detail payloads use `length` for each file entry.
    size_raw = value.get("size_bytes", value.get("size", value.get("filesize", value.get("length", 0))))
    parsed_size = _coerce_integer(size_raw)
    size = max(0, parsed_size) if parsed_size is not None else 0
    raw_type = str(value.get("episode_type") or value.get("type") or "UNKNOWN").upper()
    try:
        episode_type = EpisodeType(raw_type)
    except ValueError:
        episode_type = EpisodeType.UNKNOWN
    return FileEntry(
        path=path,
        size_bytes=size,
        season_number=_optional_positive_int(value.get("season_number", value.get("season"))),
        episode_type=episode_type,
        episode_number=_optional_positive_int(value.get("episode_number", value.get("episode"))),
        absolute_number=_optional_positive_int(value.get("absolute_number", value.get("absolute_episode"))),
        confidence=0.0,
        evidence="provider file metadata; episode mapping not resolver-confirmed",
        offset_bytes=_optional_nonnegative_int(value.get("offset_bytes", value.get("offset"))),
    )



def _http_download_url(value: Any) -> str:
    """Accept only explicit public HTTP(S) download URLs without embedded credentials."""
    if not isinstance(value, str) or not value.strip():
        return ""
    candidate = value.strip()
    try:
        parsed = urlparse(candidate)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    if parsed.username is not None or parsed.password is not None:
        return ""
    if any(ord(char) < 32 for char in candidate):
        return ""
    return candidate


def _http_page_url(value: Any, torrent_file_url: str = "") -> str:
    """Accept a release page URL, never an obvious or explicitly identified torrent download."""
    if not isinstance(value, str) or not value.strip():
        return ""
    candidate = value.strip()
    try:
        parsed = urlparse(candidate)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return ""
    if parsed.username is not None or parsed.password is not None:
        return ""
    if any(ord(char) < 32 for char in candidate):
        return ""
    if candidate == torrent_file_url or parsed.path.lower().endswith(".torrent"):
        return ""
    return candidate


def normalize_release(provider: str, row: dict) -> Release | None:
    title = str(row.get("title") or row.get("name") or "").strip()
    if not title: return None
    size_raw = row.get("totalsize", row.get("filesize", row.get("total_size", row.get("size_bytes", row.get("size", 0)))))
    parsed_release_size = _coerce_integer(size_raw)
    size = max(0, parsed_release_size) if parsed_release_size is not None else 0
    raw_files = row.get("files")
    explicit_batch = row.get("batch") is True or row.get("is_batch") is True
    manifest_batch = _has_multi_video_manifest(raw_files)
    parsed = parse_release_title(
        title, batch_hint=(explicit_batch or manifest_batch)
    )
    raw_info_hash = str(row.get("btih") or row.get("infohash") or row.get("info_hash") or "").strip()
    info_hash = canonical_btih(raw_info_hash) or ""
    magnet = str(row.get("magnet") or row.get("magnet_uri") or row.get("magnet_link") or "")
    magnet_hash = None
    if magnet:
        for xt in parse_qs(urlparse(magnet).query).get("xt", []):
            if xt.lower().startswith("urn:btih:"):
                magnet_hash = canonical_btih(xt)
                if magnet_hash:
                    break
    magnet_conflict = bool(info_hash and magnet_hash and info_hash != magnet_hash)
    if magnet_conflict:
        # Do not expose or reconstruct a magnet whose torrent identity conflicts
        # with the explicit BTIH supplied by the provider.
        magnet = ""
    elif not info_hash and magnet_hash:
        info_hash = magnet_hash
    if not magnet and info_hash and not magnet_conflict:
        magnet = f"magnet:?xt=urn:btih:{info_hash}"
    def nonnegative_int(*values):
        for value in values:
            parsed_value = _coerce_integer(value)
            if parsed_value is not None:
                return max(0, parsed_value)
        return 0
    tid = row.get("id")
    torrent_file_url = _http_download_url(next((row.get(key) for key in (
        "torrent_file_url", "torrent_download_url", "download_url", "download_link", "torrent_file"
    ) if row.get(key)), ""))
    # Provider APIs use several names for the human-facing release page.
    # Preserve all explicitly supplied page links; never substitute a download
    # endpoint or synthesize a tracker URL from an opaque provider ID.
    raw_source_urls = row.get("source_urls")
    source_candidates = []
    if isinstance(raw_source_urls, list):
        source_candidates.extend(raw_source_urls)
    for key in ("page_url", "source_url", "details_url", "detail_url",
                "view_url", "permalink", "web_url", "torrent_url", "link", "url"):
        value = row.get(key)
        if value:
            source_candidates.append(value)
    # Some provider search APIs expose only a native torrent ID and omit
    # the browser URL. Build a source page only for documented, provider-owned
    # routes; never reuse a download endpoint or guess from an opaque ID.
    native_id = row.get("id")
    if isinstance(native_id, (int, str)) and not isinstance(native_id, bool):
        native_id = str(native_id).strip()
    else:
        native_id = ""
    if native_id.isdigit() and int(native_id) > 0:
        if provider == "nekobt":
            # nekoBT's documented torrent links use /torrents/{torrent_id}.
            source_candidates.append(f"https://nekobt.to/torrents/{native_id}")
        elif provider == "tsukihime":
            # TsukiHime's documented source shortcuts require an upstream ID,
            # not its own internal torrent ID. Use only explicit upstream IDs.
            upstream_id = next((row.get(key) for key in (
                "source_id", "upstream_id", "source_torrent_id", "external_id"
            ) if row.get(key) is not None), None)
            try:
                source_kind = int(row.get("main_source"))
            except (TypeError, ValueError):
                source_kind = None
            if isinstance(upstream_id, (int, str)) and not isinstance(upstream_id, bool):
                upstream_id = str(upstream_id).strip()
                if upstream_id.isdigit() and int(upstream_id) > 0:
                    if source_kind == 1:
                        source_candidates.append(f"https://nyaa.si/view/{upstream_id}")
                    elif source_kind == 2:
                        source_candidates.append(f"https://sukebei.nyaa.si/view/{upstream_id}")
                    elif source_kind == 3:
                        source_candidates.append(f"https://nekobt.to/torrents/{upstream_id}")
    source_urls = []
    for candidate in source_candidates:
        safe_url = _http_page_url(candidate, torrent_file_url)
        if safe_url and safe_url not in source_urls:
            source_urls.append(safe_url)
    page_url = source_urls[0] if source_urls else ""
    group = row.get("group")
    if isinstance(group, dict): group = group.get("name")
    files = [normalize_file_entry(item) for item in raw_files] if isinstance(raw_files, list) else []
    return Release(provider=provider, title=title, size_bytes=size, release_kind=parsed.release_kind,
        season_number=parsed.season_number, episode_type=parsed.episode_type, episodes=list(parsed.episodes),
        is_batch=parsed.is_batch, seeders=nonnegative_int(row.get("seeders")), leechers=nonnegative_int(row.get("leechers")),
        info_hash=info_hash, magnet=magnet, torrent_file_url=torrent_file_url, page_url=page_url, files=files,
        group=str(group or row.get("group_name") or ""),
        source_providers=[provider], source_urls=source_urls,
        provider_ids={provider: str(tid)} if tid is not None else {},
        external_ids={provider: str(tid) if tid is not None else None,
        "raw_episode_ids": row.get("media_episode_ids"), "raw_media_id": row.get("media_id"), "manifest_declared_file_count": _manifest_file_count(row.get("filecount", row.get("file_count"))), "batch_classification_evidence": ("explicit_provider_batch_flag" if explicit_batch else "multi_video_file_manifest" if manifest_batch else None), "raw": row})


def invalid_result(provider: str, message: str) -> ProviderResult:
    return ProviderResult(provider=provider, status=ProviderStatus.INVALID_SCHEMA, error=message)
