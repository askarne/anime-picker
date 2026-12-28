import pytest

from anime_picker.domain import (
    EpisodeKey,
    EpisodeType,
    FileEntry,
    ProviderResult,
    ProviderStatus,
    Release,
    ReleaseKind,
)
from anime_picker.orchestrator import SearchReport
from anime_picker.release_discovery import (
    bind_batch_file_key,
    bind_episode_key,
    build_discovery_report,
)


def test_episode_resolver_key_is_attached_without_guessing_identity():
    release = Release(
        provider="provider-a",
        title="Example S01E01 WEB-DL",
        size_bytes=100,
        release_kind=ReleaseKind.WEB,
        anime_identity="anilist:10",
        season_number=1,
        episode_type=EpisodeType.TV,
        episodes=[1],
    )
    key = EpisodeKey("anilist:10", 1, EpisodeType.TV, 1, 13)
    bind_episode_key(release, key, confidence=0.99, evidence="AniDB binding fixture")
    assert release.resolved_episode_keys == [key]
    assert release.external_ids["episode_resolution"]["1"]["absolute_number"] == 13


def test_episode_binding_rejects_identity_mismatch():
    release = Release(
        provider="provider-a", title="Example", size_bytes=100,
        anime_identity="anilist:10",
    )
    with pytest.raises(ValueError, match="identity"):
        bind_episode_key(release, EpisodeKey("anilist:11", 1, EpisodeType.TV, 1))


def test_batch_file_episode_binding_completes_manifest():
    release = Release(
        provider="provider-a", title="Example Season 1 Batch", size_bytes=1000,
        release_kind=ReleaseKind.BLURAY, anime_identity="anilist:10",
        season_number=1, episode_type=EpisodeType.TV, is_batch=True,
        files=[FileEntry("01.mkv", 500, season_number=1)],
    )
    bind_batch_file_key(
        release, 0, EpisodeKey("anilist:10", 1, EpisodeType.TV, 1, 1),
        confidence=0.98, evidence="resolved source episode",
    )
    assert release.files[0].episode_number == 1
    assert release.files[0].absolute_number == 1
    assert release.files[0].confidence == 0.98


def test_discovery_report_keeps_provider_failures_visible():
    good = Release(
        provider="provider-a", title="Example S01E01 WEB-DL", size_bytes=100,
        release_kind=ReleaseKind.WEB, anime_identity="anilist:10",
        season_number=1, episode_type=EpisodeType.TV, episodes=[1],
    )
    results = [
        ProviderResult("provider-a", ProviderStatus.OK, items=[good]),
        ProviderResult("provider-b", ProviderStatus.UNAVAILABLE, error="timeout"),
    ]
    report = build_discovery_report(results, anime_identity="anilist:10")
    assert report["diagnostics"]["provider_failure_present"] is True
    assert [item["provider"] for item in report["diagnostics"]["provider_results"]] == [
        "provider-a", "provider-b"
    ]


def test_episode_binding_rejects_non_positive_numbering():
    release = Release(
        provider="provider-a", title="Example", size_bytes=100,
        anime_identity="anilist:10",
    )
    with pytest.raises(ValueError, match="positive"):
        bind_episode_key(release, EpisodeKey("anilist:10", 1, EpisodeType.TV, 0))


def test_discovery_report_accepts_search_orchestrator_report():
    good = Release(
        provider="provider-a", title="Example S01E01 WEB-DL", size_bytes=100,
        release_kind=ReleaseKind.WEB, anime_identity="anilist:10",
        season_number=1, episode_type=EpisodeType.TV, episodes=[1],
    )
    search_report = SearchReport(
        query="Example",
        providers={"provider-a": ProviderResult("provider-a", ProviderStatus.OK, items=[good])},
    )
    report = build_discovery_report(search_report, anime_identity="anilist:10")
    assert report["diagnostics"]["eligible_candidates"] == 1
