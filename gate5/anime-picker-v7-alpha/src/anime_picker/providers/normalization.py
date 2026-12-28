from __future__ import annotations
from typing import Any
from urllib.parse import parse_qs, urlparse
from ..domain import Release, ProviderResult, ProviderStatus
from ..classifier import parse_release_title
from ..deduplication import canonical_btih


def rows_from_payload(payload: Any, *, keys=("results", "items", "torrents", "data")) -> list[dict] | None:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if not isinstance(payload, dict): return None
    candidates = [payload]
    data = payload.get("data")
    if isinstance(data, dict): candidates.insert(0, data)
    for obj in candidates:
        for key in keys:
            value = obj.get(key)
            if isinstance(value, list): return [x for x in value if isinstance(x, dict)]
    return None


def normalize_release(provider: str, row: dict) -> Release | None:
    title = str(row.get("title") or row.get("name") or "").strip()
    if not title: return None
    size_raw = row.get("totalsize", row.get("filesize", row.get("total_size", row.get("size_bytes", row.get("size", 0)))))
    try: size = max(0, int(size_raw or 0))
    except (TypeError, ValueError): size = 0
    parsed = parse_release_title(title, batch_hint=bool(row.get("batch") or row.get("is_batch")))
    raw_info_hash = str(row.get("btih") or row.get("infohash") or row.get("info_hash") or "").strip()
    info_hash = canonical_btih(raw_info_hash) or ""
    magnet = str(row.get("magnet") or "")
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
            try: return max(0, int(value or 0))
            except (TypeError, ValueError): pass
        return 0
    tid = row.get("id")
    page_url = str(row.get("url") or row.get("page_url") or "")
    group = row.get("group")
    if isinstance(group, dict): group = group.get("name")
    return Release(provider=provider, title=title, size_bytes=size, release_kind=parsed.release_kind,
        season_number=parsed.season_number, episode_type=parsed.episode_type, episodes=list(parsed.episodes),
        is_batch=parsed.is_batch, seeders=nonnegative_int(row.get("seeders")), leechers=nonnegative_int(row.get("leechers")),
        info_hash=info_hash, magnet=magnet, page_url=page_url,
        group=str(group or row.get("group_name") or ""),
        source_providers=[provider], source_urls=[page_url] if page_url else [],
        provider_ids={provider: str(tid)} if tid is not None else {},
        external_ids={provider: str(tid) if tid is not None else None,
        "raw_episode_ids": row.get("media_episode_ids"), "raw_media_id": row.get("media_id"), "raw": row})


def invalid_result(provider: str, message: str) -> ProviderResult:
    return ProviderResult(provider=provider, status=ProviderStatus.INVALID_SCHEMA, error=message)
