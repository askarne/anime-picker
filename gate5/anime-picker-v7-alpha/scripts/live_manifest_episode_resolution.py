"""Resolve current live provider manifests with official AniDB episode IDs.

The AniDB binding rows are captured by the preceding official XML verification job.
Provider manifests are captured by the read-only provider smoke job. No positional
mapping of provider episode-ID arrays is performed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from anime_picker.domain import EpisodeType, ExternalId, FileEntry, Release, ReleaseKind
from anime_picker.episode_resolver import EpisodeBinding, EpisodeResolver
from anime_picker.identity import AnimeIdentity
from anime_picker.providers.anidb import AniDBAnime, AniDBEpisode, AniDBIdentityMapping
from anime_picker.providers.anilist import AniListTitle
from anime_picker.release_discovery import resolve_batch_manifest

ROOT = Path.cwd()
PROVIDER_EVIDENCE = ROOT / "artifacts/providers/gate6-live-provider-evidence.json"
ANIDB_EVIDENCE = ROOT / "artifacts/anidb/gate6-anidb-crosswalk-evidence.json"
OUTPUT = ROOT / "gate6-live-manifest-resolution-evidence.json"
TOKEN = re.compile(r"(?i)(?<![A-Z0-9])S(\d{1,2})E(\d{1,3})(?!\d)")


def load_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"{path.name} must contain a JSON object")
    return value


def main() -> None:
    provider_data = load_json(PROVIDER_EVIDENCE)
    anidb_data = load_json(ANIDB_EVIDENCE)
    checks = provider_data.get("checks")
    crosswalks = anidb_data.get("crosswalks")
    if not isinstance(checks, list) or not isinstance(crosswalks, list):
        raise RuntimeError("Provider/AniDB evidence artifact schema mismatch")

    crosswalk_by_season = {
        row.get("season"): row for row in crosswalks if isinstance(row, dict)
    }
    if set(crosswalk_by_season) != {1, 2}:
        raise RuntimeError("Official AniDB evidence must contain S01 and S02 crosswalks")

    targets = [
        ("nekobt", "detail", 2, 10, 2),
        ("tsukihime", "detail", 1, 28, 0),
        ("tsukihime", "detail_s02", 2, 10, 0),
    ]
    results = []

    for provider, operation, season, expected_episodes, expected_extras in targets:
        record = next(
            (
                item for item in checks
                if isinstance(item, dict)
                and item.get("provider") == provider
                and item.get("operation") == operation
                and item.get("status") == 200
            ),
            None,
        )
        if record is None:
            raise RuntimeError(f"Missing successful provider evidence: {provider}/{operation}")

        manifest = record.get("manifest_files")
        if not isinstance(manifest, list) or not manifest:
            raise RuntimeError(f"Missing manifest_files for {provider}/{operation}")
        files = []
        for index, item in enumerate(manifest):
            if not isinstance(item, dict):
                raise RuntimeError(f"Malformed manifest row {index} for {provider}/{operation}")
            path = item.get("path")
            size = item.get("size_bytes")
            offset = item.get("offset_bytes")
            if not isinstance(path, str) or not path.strip():
                raise RuntimeError(f"Missing file path at {provider}/{operation}/{index}")
            if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
                raise RuntimeError(f"Invalid file size at {provider}/{operation}/{index}")
            if offset is not None and (
                isinstance(offset, bool) or not isinstance(offset, int) or offset < 0
            ):
                raise RuntimeError(f"Invalid file offset at {provider}/{operation}/{index}")
            files.append(FileEntry(path=path, size_bytes=size, offset_bytes=offset))

        tokens = []
        for item in files:
            matches = TOKEN.findall(item.path.rsplit("/", 1)[-1])
            if len(matches) == 1:
                tokens.append((int(matches[0][0]), int(matches[0][1])))
        seasons = {value[0] for value in tokens}
        episode_numbers = sorted(value[1] for value in tokens)
        if seasons != {season} or episode_numbers != list(range(1, expected_episodes + 1)):
            raise RuntimeError(
                f"{provider}/{operation} filename coverage mismatch: "
                f"seasons={sorted(seasons)} episodes={episode_numbers}"
            )

        crosswalk = crosswalk_by_season[season]
        rows = crosswalk.get("episode_bindings")
        if not isinstance(rows, list) or len(rows) != expected_episodes:
            raise RuntimeError(f"Official AniDB S{season:02d} binding count mismatch")
        if [row.get("episode_number") for row in rows] != list(range(1, expected_episodes + 1)):
            raise RuntimeError(f"Official AniDB S{season:02d} binding sequence mismatch")

        anidb_episodes = tuple(
            AniDBEpisode(
                anidb_episode_id=row["anidb_episode_id"],
                episode_type=EpisodeType.TV,
                episode_type_code=1,
                episode_number=row["episode_number"],
                episode_number_raw=str(row["episode_number"]),
            )
            for row in rows
        )
        anime = AniDBAnime(
            anidb_id=crosswalk["anidb_id"],
            anime_type="TV",
            episode_count=expected_episodes,
            titles=(),
            episodes=anidb_episodes,
            raw_type="TV Series",
        )
        identity_key = f"anilist:{crosswalk['anilist_id']}"
        identity = AnimeIdentity(
            identity_key=identity_key,
            external_ids=(
                ExternalId("anilist", str(crosswalk["anilist_id"])),
                ExternalId("mal", str(crosswalk["mal_id"])),
                ExternalId("anidb", str(crosswalk["anidb_id"])),
            ),
            title=AniListTitle(romaji=f"Frieren Season {season}"),
            synonyms=(),
            format="TV",
            season_year=None,
            episodes=expected_episodes,
            country_of_origin="JP",
            relations=(),
        )
        mapping = AniDBIdentityMapping(
            anilist_id=crosswalk["anilist_id"],
            anidb_id=crosswalk["anidb_id"],
            matched_namespace="mal",
            matched_value=str(crosswalk["mal_id"]),
            evidence="Official AniDB HTTP XML exact resource type 2 crosswalk",
        )
        bindings = tuple(
            EpisodeBinding(
                anidb_episode_id=row["anidb_episode_id"],
                season_number=season,
                absolute_number=None,
                evidence="Official AniDB HTTP XML verified episode binding",
            )
            for row in rows
        )
        release = Release(
            provider=provider,
            title=f"Live {provider} Frieren S{season:02d} batch",
            size_bytes=sum(item.size_bytes for item in files),
            release_kind=ReleaseKind.BLURAY,
            anime_identity=identity_key,
            season_number=season,
            episode_type=EpisodeType.TV,
            is_batch=True,
            files=files,
        )
        outcomes = resolve_batch_manifest(
            release, identity, mapping, anime, EpisodeResolver(), bindings=bindings
        )
        resolved = [item for item in outcomes if item.get("status") == "RESOLVED"]
        extras = [item for item in outcomes if item.get("status") == "NON_EPISODE_EXTRA"]
        unexpected = [
            item for item in outcomes
            if item.get("status") not in {"RESOLVED", "NON_EPISODE_EXTRA"}
        ]
        if len(resolved) != expected_episodes or len(extras) != expected_extras or unexpected:
            raise RuntimeError(
                f"{provider}/{operation} resolver mismatch: resolved={len(resolved)} "
                f"extras={len(extras)} unexpected={unexpected}"
            )
        resolved_numbers = [item.get("episode") for item in resolved]
        if sorted(resolved_numbers) != list(range(1, expected_episodes + 1)):
            raise RuntimeError(f"{provider}/{operation} did not resolve every expected episode exactly once")

        results.append({
            "provider": provider,
            "operation": operation,
            "season": season,
            "anilist_id": crosswalk["anilist_id"],
            "mal_id": crosswalk["mal_id"],
            "anidb_id": crosswalk["anidb_id"],
            "file_count": len(files),
            "resolved_episode_count": len(resolved),
            "non_episode_extra_count": len(extras),
            "resolved_anidb_episode_ids": [
                item["anidb_episode_id"] for item in resolved
            ],
            "result": "PASS",
        })
        print(
            f"PASS live manifest resolver: {provider}/{operation}; "
            f"S{season:02d}; resolved={len(resolved)}; extras={len(extras)}"
        )

    OUTPUT.write_text(
        json.dumps({"schema_version": 1, "checks": results}, indent=2),
        encoding="utf-8",
    )
    print("PASS live provider manifests through Gate 5 EpisodeResolver: 3/3")


if __name__ == "__main__":
    main()
