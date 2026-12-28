from __future__ import annotations
from collections import defaultdict
from .domain import EpisodeKey, Release, ReleaseKind, SeaDexState


def _public(release: Release) -> dict:
    return {
        "provider": release.provider, "title": release.title,
        "release_kind": release.release_kind.value,
        "season": release.season_number, "episode_type": release.episode_type.value,
        "episodes": list(release.episodes), "size_bytes": release.size_bytes,
        "seeders": release.seeders, "seadex_state": release.seadex_state.value,
        "info_hash": release.info_hash, "page_url": release.page_url,
        "is_batch": release.is_batch,
    }


def build_ranked_report(releases: list[Release], *, anime_identity: str,
                        season_number: int | None = None) -> dict:
    valid = [r for r in releases if r.size_bytes > 0 and
             (r.anime_identity is None or r.anime_identity == anime_identity)]
    pools: dict[EpisodeKey, list[Release]] = defaultdict(list)
    for r in valid:
        if r.is_batch or len(r.episodes) != 1:
            continue
        if season_number is not None and r.season_number != season_number:
            continue
        key = r.episode_key(r.episodes[0])
        if key is not None:
            pools[key].append(r)

    smallest_web: dict[str, dict] = {}
    for key, pool in sorted(pools.items(), key=lambda x: (x[0].season_number or 0, x[0].episode_type.value, x[0].episode_number or 0)):
        web = [r for r in pool if r.release_kind == ReleaseKind.WEB]
        if not web:
            continue
        winner = min(web, key=lambda r: r.size_bytes)
        smallest_web[f"{key.season_number}:{key.episode_type.value}:{key.episode_number}"] = {
            "smallest": _public(winner),
            "alternatives": [_public(r) for r in sorted(web, key=lambda r: r.size_bytes) if r is not winner],
            "rule": "WEB only; exact anime/season/type/episode key; raw bytes",
        }

    bd_batches = [r for r in valid if r.release_kind == ReleaseKind.BLURAY and r.is_batch and
                  (season_number is None or r.season_number == season_number)]
    # Do not compare unidentified or multi-season batches as if they were equivalent.
    comparable_bd = [r for r in bd_batches if r.anime_identity == anime_identity and r.season_number is not None]
    smallest_bd = min(comparable_bd, key=lambda r: r.size_bytes) if comparable_bd else None

    def best_key(r: Release) -> tuple:
        seadex_rank = {SeaDexState.BEST: 0, SeaDexState.ALT: 1,
                       SeaDexState.UNMUXED: 3, SeaDexState.NONE: 2}[r.seadex_state]
        kind_rank = {ReleaseKind.BLURAY: 0, ReleaseKind.WEB: 1, ReleaseKind.OTHER: 2}[r.release_kind]
        return (seadex_rank, kind_rank, -r.seeders, r.size_bytes)

    return {
        "anime_identity": anime_identity,
        "smallest_web_per_episode": smallest_web,
        "smallest_bluray_batch": _public(smallest_bd) if smallest_bd else None,
        "best_overall": [_public(r) for r in sorted(valid, key=best_key)[:25]],
        "warnings": ["Unidentified or season-unknown releases are not merged into episode buckets.",
                     "SeaDex UNMUXED is not ranked as a ready-to-play file."]
    }
