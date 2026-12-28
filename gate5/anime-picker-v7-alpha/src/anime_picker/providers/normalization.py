from __future__ import annotations
from typing import Any
from ..domain import Release, ProviderResult, ProviderStatus
from ..classifier import parse_release_title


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
    info_hash = str(row.get("btih") or row.get("infohash") or row.get("info_hash") or "").strip().lower()
    magnet = str(row.get("magnet") or "")
    if not magnet and len(info_hash) == 40 and all(c in "0123456789abcdef" for c in info_hash):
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
