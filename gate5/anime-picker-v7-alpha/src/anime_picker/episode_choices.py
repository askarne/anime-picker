"""Episode-level choices. Quality evidence and byte size are separate signals."""
from collections import defaultdict
import re
from .domain import EpisodeKey, EpisodeType, ReleaseKind, SeaDexState

def resolution(title):
    # Unknown is not silently treated as 1080p.
    matches = {int(x) for x in re.findall(r"(?i)(?<![a-z0-9])(480|576|720|1080|1440|2160)p(?![a-z0-9])", title)}
    return next(iter(matches)) if len(matches) == 1 else None


def _mega_urls(value):
    """Return only explicitly supplied MEGA share URLs from provider metadata."""
    found = set()
    pattern = re.compile(r"https?://(?:www[.])?(?:mega[.]nz|mega[.]co[.]nz)/[^ ]+", re.IGNORECASE)
    def visit(item, depth=0):
        if depth > 8 or len(found) >= 20:
            return
        if isinstance(item, str):
            for match in pattern.findall(item):
                clean = match.split(chr(34), 1)[0].split(chr(39), 1)[0].rstrip(".,);]")
                found.add(clean)
        elif isinstance(item, dict):
            for child in item.values(): visit(child, depth + 1)
        elif isinstance(item, (list, tuple)):
            for child in item: visit(child, depth + 1)
    visit(value)
    return sorted(found)


def episode_choices(releases, anime_identity, season_number=None):
    """Input must already be deduplicated and identity-verified by ranking."""
    pools = defaultdict(list)
    for r in releases:
        if r.anime_identity != anime_identity or r.release_kind not in {ReleaseKind.WEB, ReleaseKind.BLURAY}:
            continue
        if r.is_batch:
            entries = [(EpisodeKey(anime_identity, f.season_number, f.episode_type,
                                  f.episode_number, f.absolute_number), f.size_bytes, f.path)
                       for f in r.files if f.confidence > 0 and f.episode_type != EpisodeType.UNKNOWN
                       and (f.episode_number is not None or f.absolute_number is not None)
                       and f.season_number is not None]
        else:
            keys = r.resolved_episode_keys or (
                [r.episode_key(r.episodes[0])] if len(r.episodes) == 1 and r.episode_type != EpisodeType.UNKNOWN else [])
            entries = [(k, r.size_bytes, None) for k in keys if k is not None]
        for key, size, path in entries:
            if (key.anime_identity != anime_identity or key.episode_type == EpisodeType.UNKNOWN
                or (season_number is not None and key.season_number != season_number)
                or not key.resolved or not isinstance(size, int) or isinstance(size, bool) or size <= 0):
                continue
            pools[(key, r.release_kind)].append((r, size, path))
    result = []
    quality = {SeaDexState.BEST: 0, SeaDexState.ALT: 1, SeaDexState.NONE: 2, SeaDexState.UNMUXED: 3}
    for (key, release_kind), rows in sorted(
        pools.items(),
        key=lambda x: (
            x[0][0].season_number or 0,
            0 if x[0][1] == ReleaseKind.WEB else 1,
            x[0][0].episode_type.value,
            x[0][0].episode_number or 0,
            x[0][0].absolute_number or 0,
        ),
    ):
        def tier(row):
            r = row[0]
            return (quality[r.seadex_state], -(resolution(r.title) or 0))
        def order(row):
            r, size, path = row
            return (*tier(row), size, r.title.casefold(), r.provider, r.info_hash, path or "")
        ordered = sorted(rows, key=order)
        def public(row):
            r, size, path = row
            return {"title": r.title, "provider": r.provider, "source_providers": r.source_providers or [r.provider],
                    "page_url": r.page_url, "source_urls": list(r.source_urls or ([r.page_url] if r.page_url else [])),
                    "mega_urls": _mega_urls([r.page_url, r.source_urls, r.external_ids]),
                    "info_hash": r.info_hash, "size_bytes": size,
                    "torrent_size_bytes": r.size_bytes, "file_path": path, "is_batch": r.is_batch,
                    "release_kind": r.release_kind.value, "seadex_state": r.seadex_state.value,
                    "resolution": resolution(r.title), "mega_urls": _mega_urls([r.page_url, r.source_urls, r.external_ids])}
        smallest = min(ordered, key=lambda row: (row[1], order(row)))
        result.append({"season": key.season_number, "episode_type": key.episode_type.value,
                       "episode": key.episode_number, "absolute_number": key.absolute_number,
                       "release_kind": release_kind.value,
                       "smallest": public(smallest),
                       "alternatives": [public(row) for row in sorted(
                           (row for row in rows if row is not smallest), key=order
                       )],
                       "recommended": public(ordered[0]),
                       "smallest_in_top_quality_tier": public(min((row for row in ordered if tier(row) == tier(ordered[0])), key=order)),
                       "quality_rule": "Versions are separated by WEB and BLURAY. The displayed default is the smallest file by bytes; alternatives remain available in the expandable list. Quality evidence is retained separately."})
    return result
