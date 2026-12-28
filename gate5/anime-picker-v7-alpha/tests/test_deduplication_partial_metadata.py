from anime_picker.deduplication import deduplicate_releases
from anime_picker.domain import EpisodeType, FileEntry, Release, ReleaseKind


def test_same_btih_merges_incomplete_secondary_provider_metadata():
    rich = Release(
        provider="nekobt",
        title="Shared S02 BD release",
        size_bytes=1000,
        release_kind=ReleaseKind.BLURAY,
        anime_identity="anilist:182255",
        season_number=2,
        episode_type=EpisodeType.TV,
        is_batch=True,
        info_hash="a" * 40,
        files=[FileEntry("episode-01.mkv", 1000)],
        provider_ids={"nekobt": "n-1"},
        external_ids={"raw": {"batch": True}},
        source_providers=["nekobt"],
    )
    sparse = Release(
        provider="tsukihime",
        title="Shared S02 BD release",
        size_bytes=1000,
        release_kind=ReleaseKind.BLURAY,
        anime_identity=None,
        season_number=2,
        episode_type=EpisodeType.TV,
        is_batch=False,  # no batch flag was supplied by this provider
        info_hash="a" * 40,
        provider_ids={"tsukihime": "t-1"},
        external_ids={"raw": {}},
        source_providers=["tsukihime"],
    )

    report = deduplicate_releases([rich, sparse])

    assert report.duplicate_count == 1
    assert report.conflicts == []
    assert len(report.releases) == 1
    merged = report.releases[0]
    assert merged.anime_identity == "anilist:182255"
    assert merged.is_batch is True
    assert len(merged.files) == 1
    assert merged.source_providers == ["nekobt", "tsukihime"]
    assert merged.provider_ids["nekobt"] == "n-1"
    assert merged.provider_ids["tsukihime"] == "t-1"


def test_explicit_conflicting_provider_batch_flags_remain_separate():
    first = Release(
        provider="provider-a",
        title="Shared release",
        size_bytes=1000,
        release_kind=ReleaseKind.BLURAY,
        info_hash="b" * 40,
        is_batch=True,
        external_ids={"raw": {"batch": True}},
    )
    second = Release(
        provider="provider-b",
        title="Shared release",
        size_bytes=1000,
        release_kind=ReleaseKind.BLURAY,
        info_hash="b" * 40,
        is_batch=False,
        external_ids={"raw": {"batch": False}},
    )

    report = deduplicate_releases([first, second])

    assert report.duplicate_count == 0
    assert len(report.releases) == 2
    assert report.conflict_details[0]["conflicting_fields"] == ["is_batch"]
