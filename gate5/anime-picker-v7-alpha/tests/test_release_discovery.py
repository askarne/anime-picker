import pytest
from pathlib import Path

from anime_picker.domain import (
    EpisodeKey,
    EpisodeType,
    FileEntry,
    ProviderResult,
    ProviderStatus,
    Release,
    ReleaseKind,
    SeaDexState,
)
from anime_picker.orchestrator import SearchReport
from anime_picker.identity import AnimeIdentity
from anime_picker.domain import ExternalId
from anime_picker.providers.anilist import AniListTitle
from anime_picker.providers.anidb import parse_anime_xml, AniDBIdentityMapping
from anime_picker.episode_resolver import EpisodeResolver, EpisodeBinding
from anime_picker.release_discovery import (
    bind_batch_file_key,
    bind_episode_key,
    build_discovery_report,
    apply_seadex_lookup,
    resolve_batch_manifest,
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


def test_provider_to_identity_episode_dedup_and_ranking_pipeline():
    from anime_picker.providers.normalization import normalize_release

    first = normalize_release("provider-a", {
        "title": "[Group] Example S01E01 WEB-DL",
        "size": 1500,
        "btih": "a" * 40,
        "url": "https://provider-a.example/item/1",
    })
    second = normalize_release("provider-b", {
        "title": "[Group] Example S01E01 WEB-DL",
        "size": 1500,
        "btih": "a" * 40,
        "url": "https://provider-b.example/item/9",
    })
    assert first is not None and second is not None

    # Identity is assigned only after the upstream identity resolver confirms it.
    for release in (first, second):
        release.anime_identity = "anilist:10"
        bind_episode_key(
            release,
            EpisodeKey("anilist:10", 1, EpisodeType.TV, 1, 1),
            confidence=0.99,
            evidence="integration fixture",
        )

    report = build_discovery_report(
        [
            ProviderResult("provider-a", ProviderStatus.OK, items=[first]),
            ProviderResult("provider-b", ProviderStatus.OK, items=[second]),
        ],
        anime_identity="anilist:10",
    )

    assert report["diagnostics"]["input_candidates"] == 2
    assert report["diagnostics"]["deduplicated_candidates"] == 1
    assert report["diagnostics"]["eligible_candidates"] == 1
    assert report["smallest_web_per_episode"]["1:TV:1:abs1"]["smallest"]["size_bytes"] == 1500
    winner = report["best_overall"][0]
    assert winner["source_providers"] == ["provider-a", "provider-b"]
    assert winner["source_urls"] == [
        "https://provider-a.example/item/1",
        "https://provider-b.example/item/9",
    ]



@pytest.mark.parametrize("confidence", [float("nan"), float("inf"), float("-inf")])
def test_episode_binding_rejects_non_finite_confidence(confidence):
    release = Release(
        provider="provider-a", title="Example S01E01", size_bytes=100,
        anime_identity="anilist:10",
    )
    with pytest.raises(ValueError, match="finite"):
        bind_episode_key(
            release, EpisodeKey("anilist:10", 1, EpisodeType.TV, 1),
            confidence=confidence,
        )
    assert release.resolved_episode_keys == []
    assert release.season_number is None
    assert "episode_resolution" not in release.external_ids


@pytest.mark.parametrize("confidence", [float("nan"), float("inf"), float("-inf")])
def test_batch_file_binding_rejects_non_finite_confidence(confidence):
    release = Release(
        provider="provider-a", title="Example batch", size_bytes=100,
        anime_identity="anilist:10", is_batch=True,
        files=[FileEntry("01.mkv", 100)],
    )
    with pytest.raises(ValueError, match="finite"):
        bind_batch_file_key(
            release, 0, EpisodeKey("anilist:10", 1, EpisodeType.TV, 1),
            confidence=confidence,
        )
    assert release.files[0].season_number is None
    assert release.files[0].episode_number is None
    assert release.files[0].confidence == 0.0



def test_provider_file_manifest_flows_through_episode_binding_into_batch_ranking():
    from anime_picker.providers.normalization import normalize_release

    batch = normalize_release("provider-a", {
        "title": "[Group] Example Season 1 BluRay Batch",
        "size": 5000,
        "batch": True,
        "files": [
            {"path": "Example.S01E01.mkv", "size": 2500, "season": 1},
            {"path": "Example.S01E02.mkv", "size": 2500, "season": 1},
        ],
    })
    assert batch is not None
    assert batch.is_batch is True
    assert len(batch.files) == 2
    batch.anime_identity = "anilist:10"

    bind_batch_file_key(
        batch, 0, EpisodeKey("anilist:10", 1, EpisodeType.TV, 1),
        confidence=0.99, evidence="Episode Resolver fixture",
    )
    bind_batch_file_key(
        batch, 1, EpisodeKey("anilist:10", 1, EpisodeType.TV, 2),
        confidence=0.99, evidence="Episode Resolver fixture",
    )
    report = build_discovery_report(
        [ProviderResult("provider-a", ProviderStatus.OK, items=[batch])],
        anime_identity="anilist:10",
        season_number=1,
    )
    assert report["smallest_bluray_batch"]["title"] == "[Group] Example Season 1 BluRay Batch"
    assert [item["episode"] for item in report["smallest_bluray_batch"]["files"]] == [1, 2]


def test_seadex_lookup_binds_best_state_and_file_metadata_by_exact_hash_only():
    from anime_picker.providers.seadex import SeaDexEntry, SeaDexLookup, SeaDexTorrent

    matched = Release(
        provider="provider-a", title="Different title S01E01 WEB-DL", size_bytes=100,
        release_kind=ReleaseKind.WEB, anime_identity="anilist:1", info_hash="a" * 40,
    )
    title_only = Release(
        provider="provider-a", title="SeaDex title S01E01 WEB-DL", size_bytes=100,
        release_kind=ReleaseKind.WEB, anime_identity="anilist:1", info_hash="b" * 40,
    )
    wrong_identity = Release(
        provider="provider-a", title="Same BTIH, different anime", size_bytes=100,
        release_kind=ReleaseKind.WEB, anime_identity="anilist:2", info_hash="a" * 40,
    )
    lookup = SeaDexLookup(
        ProviderStatus.OK, 1, entries=[],
    )
    lookup.entries = [
        SeaDexEntry(
            "entry-1", 1, (SeaDexTorrent(
                record_id="torrent-1", info_hash="a" * 40, is_best=True,
                files=({"name": "Example.S01E01.mkv", "length": 4096},),
            ),),
        )
    ]
    warnings = apply_seadex_lookup([matched, title_only, wrong_identity], lookup, anime_identity="anilist:1")
    assert warnings == []
    assert matched.seadex_state == SeaDexState.BEST
    assert matched.files[0].size_bytes == 4096
    assert matched.files[0].confidence == 0.0
    assert title_only.seadex_state == SeaDexState.NONE
    assert wrong_identity.seadex_state == SeaDexState.NONE


def test_seadex_failed_lookup_does_not_apply_stale_curation():
    from anime_picker.providers.seadex import SeaDexEntry, SeaDexLookup, SeaDexTorrent

    release = Release(
        provider="provider-a", title="Example", size_bytes=100,
        anime_identity="anilist:1", info_hash="d" * 40,
    )
    lookup = SeaDexLookup(
        ProviderStatus.UNAVAILABLE, 1,
        entries=[SeaDexEntry("entry-1", 1, (
            SeaDexTorrent("best", info_hash="d" * 40, is_best=True),
        ))],
        error="offline",
    )
    warnings = apply_seadex_lookup([release], lookup, anime_identity="anilist:1")
    assert warnings == ["SeaDex lookup was not successful; no curation metadata applied"]
    assert release.seadex_state == SeaDexState.NONE


def test_seadex_conflicting_states_are_not_applied():
    from anime_picker.providers.seadex import SeaDexEntry, SeaDexLookup, SeaDexTorrent

    release = Release(
        provider="provider-a", title="Example", size_bytes=100,
        anime_identity="anilist:1", info_hash="c" * 40,
    )
    lookup = SeaDexLookup(ProviderStatus.OK, 1, entries=[
        SeaDexEntry("entry-1", 1, (
            SeaDexTorrent("best", info_hash="c" * 40, is_best=True),
            SeaDexTorrent("alt", info_hash="c" * 40, is_best=False),
        )),
    ])
    warnings = apply_seadex_lookup([release], lookup, anime_identity="anilist:1")
    assert len(warnings) == 1
    assert release.seadex_state == SeaDexState.NONE



def test_seadex_lookup_for_different_anilist_identity_is_not_applied():
    from anime_picker.providers.seadex import SeaDexEntry, SeaDexLookup, SeaDexTorrent

    release = Release(
        provider="provider-a", title="Example", size_bytes=100,
        anime_identity="anilist:1", info_hash="e" * 40,
    )
    lookup = SeaDexLookup(
        ProviderStatus.OK, 2,
        entries=[SeaDexEntry("entry-2", 2, (
            SeaDexTorrent("best", info_hash="e" * 40, is_best=True),
        ))],
    )

    warnings = apply_seadex_lookup(
        [release], lookup, anime_identity="anilist:1",
    )

    assert warnings == [
        "SeaDex lookup AniList ID does not match the confirmed anime identity; no curation metadata applied"
    ]
    assert release.seadex_state == SeaDexState.NONE
    assert release.files == []


def test_seadex_same_btih_conflicting_manifests_are_diagnosed_and_not_applied():
    from anime_picker.providers.seadex import SeaDexEntry, SeaDexLookup, SeaDexTorrent

    release = Release(
        provider="provider-a", title="Example", size_bytes=100,
        anime_identity="anilist:1", info_hash="f" * 40,
    )
    lookup = SeaDexLookup(ProviderStatus.OK, 1, entries=[
        SeaDexEntry("entry-1", 1, (
            SeaDexTorrent(
                "torrent-a", info_hash="f" * 40, is_best=True,
                size_bytes=100,
                files=({"name": "Example.S01E01.mkv", "length": 100},),
            ),
            SeaDexTorrent(
                "torrent-b", info_hash="f" * 40, is_best=True,
                size_bytes=100,
                files=({"name": "Example.S01E02.mkv", "length": 100},),
            ),
        )),
    ])

    warnings = apply_seadex_lookup([release], lookup, anime_identity="anilist:1")

    assert len(warnings) == 1
    assert "conflicting file manifests or sizes" in warnings[0]
    # Curation state is consistent across the exact-BTIH matches, but the
    # ambiguous file manifest must not be selected arbitrarily.
    assert release.seadex_state == SeaDexState.BEST
    assert release.files == []
    assert "seadex_file_manifest" not in release.external_ids


def test_seadex_uses_available_manifest_when_duplicate_exact_hash_row_is_empty():
    from anime_picker.providers.seadex import SeaDexEntry, SeaDexLookup, SeaDexTorrent

    release = Release(
        provider="provider-a", title="Example", size_bytes=100,
        anime_identity="anilist:1", info_hash="1" * 40,
    )
    lookup = SeaDexLookup(ProviderStatus.OK, 1, entries=[
        SeaDexEntry("entry-1", 1, (
            SeaDexTorrent("empty", info_hash="1" * 40, is_best=True),
            SeaDexTorrent(
                "with-files", info_hash="1" * 40, is_best=True,
                size_bytes=100,
                files=({"name": "Example.S01E01.mkv", "length": 100},),
            ),
        )),
    ])

    warnings = apply_seadex_lookup([release], lookup, anime_identity="anilist:1")

    assert warnings == []
    assert release.seadex_state == SeaDexState.BEST
    assert [item.path for item in release.files] == ["Example.S01E01.mkv"]
    assert release.files[0].confidence == 0.0



def test_nekobt_s02_manifest_binds_only_episode_files_to_season_two_identity():
    release = Release(
        provider="nekobt",
        title="[Ironclad] Frieren S02 Blu-ray batch",
        size_bytes=12,
        release_kind=ReleaseKind.BLURAY,
        anime_identity="anilist:182255",
        season_number=2,
        episode_type=EpisodeType.TV,
        is_batch=True,
        files=[
            FileEntry("OP3.mkv", 1, offset_bytes=0),
            FileEntry("ED3.mkv", 1, offset_bytes=1),
            *[
                FileEntry(f"Frieren.S02E{episode:02d}.mkv", 1, offset_bytes=episode + 1)
                for episode in range(1, 11)
            ],
        ],
    )

    for episode in range(1, 11):
        bind_batch_file_key(
            release,
            episode + 1,
            EpisodeKey("anilist:182255", 2, EpisodeType.TV, episode),
            confidence=0.99,
            evidence="Gate 5 resolver fixture for AniList 182255 season 2",
        )

    assert [
        (item.season_number, item.episode_type, item.episode_number)
        for item in release.files[2:]
    ] == [(2, EpisodeType.TV, episode) for episode in range(1, 11)]
    assert all(
        item.episode_number is None and item.episode_type == EpisodeType.UNKNOWN
        for item in release.files[:2]
    )


def test_nekobt_s02_manifest_rejects_season_one_identity_binding():
    release = Release(
        provider="nekobt",
        title="[Ironclad] Frieren S02 Blu-ray batch",
        size_bytes=1,
        release_kind=ReleaseKind.BLURAY,
        anime_identity="anilist:182255",
        season_number=2,
        episode_type=EpisodeType.TV,
        is_batch=True,
        files=[FileEntry("Frieren.S02E01.mkv", 1)],
    )

    with pytest.raises(ValueError, match="identity"):
        bind_batch_file_key(
            release,
            0,
            EpisodeKey("anilist:154587", 1, EpisodeType.TV, 1),
            confidence=0.99,
            evidence="wrong season identity",
        )

    assert release.files[0].episode_number is None
    assert release.files[0].confidence == 0.0


def _gate5_fixture_identity_and_anime():
    xml = (Path(__file__).parent / "fixtures/anidb/anime.xml").read_bytes()
    anime = parse_anime_xml(xml)
    identity = AnimeIdentity(
        "anilist:21", (ExternalId("anilist", "21"), ExternalId("mal", "777")),
        AniListTitle(romaji="Fixture"), (), "TV", 2021, 3, "JP", (),
    )
    mapping = AniDBIdentityMapping(21, 12345, "mal", "777", "exact resource")
    return identity, mapping, anime


def test_batch_manifest_bridge_uses_gate5_episode_resolver_and_keeps_op_unbound():
    identity, mapping, anime = _gate5_fixture_identity_and_anime()
    release = Release(
        provider="nekobt", title="Fixture S02 Blu-ray batch", size_bytes=300,
        release_kind=ReleaseKind.BLURAY, anime_identity="anilist:21",
        season_number=2, episode_type=EpisodeType.TV, is_batch=True,
        files=[FileEntry("OP3.mkv", 100), FileEntry("Fixture.S02E01.mkv", 100), FileEntry("Fixture.S02E02.mkv", 100)],
    )
    outcomes = resolve_batch_manifest(
        release, identity, mapping, anime, EpisodeResolver(),
        bindings=(EpisodeBinding(90001, 2, 1, "verified season/episode crosswalk"),),
    )
    assert [item["status"] for item in outcomes] == ["NON_EPISODE_EXTRA", "RESOLVED", "NO_MATCH"]
    assert release.files[0].episode_number is None and release.files[0].confidence == 0.0
    assert release.files[1].season_number == 2 and release.files[1].episode_number == 1
    assert release.files[1].confidence == 1.0
    assert release.files[2].episode_number is None


def test_batch_manifest_excludes_episode_numbered_files_inside_extras_directory():
    identity, mapping, anime = _gate5_fixture_identity_and_anime()
    release = Release(
        provider="nekobt", title="Fixture S02 multi-file release", size_bytes=300,
        release_kind=ReleaseKind.BLURAY, anime_identity="anilist:21",
        season_number=2, episode_type=EpisodeType.TV, is_batch=True,
        files=[
            FileEntry("Extras/[DB] Marumaru no Mahou - 13.mkv", 100),
            FileEntry("Extras/[DB] Marumaru no Mahou - 14.mkv", 100),
            FileEntry("Season 2/[DB] Sousou no Frieren - 01.mkv", 100),
        ],
    )
    outcomes = resolve_batch_manifest(
        release, identity, mapping, anime, EpisodeResolver(),
        bindings=(EpisodeBinding(90001, 2, 1, "verified season/episode crosswalk"),),
    )
    assert [item["status"] for item in outcomes] == [
        "NON_EPISODE_EXTRA", "NON_EPISODE_EXTRA", "RESOLVED",
    ]
    assert [item.episode_number for item in release.files] == [None, None, 1]


def test_batch_manifest_bridge_rejects_filename_season_conflict_before_resolution():
    identity, mapping, anime = _gate5_fixture_identity_and_anime()
    release = Release(
        provider="nekobt", title="Fixture S02 batch", size_bytes=100,
        anime_identity="anilist:21", season_number=2,
        episode_type=EpisodeType.TV, is_batch=True,
        files=[FileEntry("Fixture.S01E01.mkv", 100)],
    )
    outcomes = resolve_batch_manifest(
        release, identity, mapping, anime, EpisodeResolver(),
        bindings=(EpisodeBinding(90001, 2, 1, "verified crosswalk"),),
    )
    assert outcomes == [{"file_index": 0, "status": "FILENAME_SEASON_MISMATCH"}]
    assert release.files[0].episode_number is None

def test_frieren_s02_synthetic_anidb_crosswalk_resolves_all_ten_files_through_gate5():
    """Contract integration fixture; its AniDB episode IDs are synthetic, not live claims."""
    from anime_picker.providers.anilist import AniListCandidate
    from anime_picker.providers.anidb import map_from_anidb_xml

    xml = (Path(__file__).parent / "fixtures/anidb/frieren_s02_contract.xml").read_bytes()
    candidate = AniListCandidate(
        anilist_id=182255,
        external_ids=(ExternalId("anilist", "182255"), ExternalId("mal", "59978")),
        title=AniListTitle(
            romaji="Sousou no Frieren 2nd Season",
            english="Frieren: Beyond Journey's End Season 2",
            native="葬送のフリーレン 第2期",
        ),
        format="TV",
        season_year=2026,
        episodes=10,
        country_of_origin="JP",
    )
    mapping = map_from_anidb_xml(candidate, xml)
    assert mapping is not None
    assert (mapping.anilist_id, mapping.anidb_id) == (182255, 18886)
    assert mapping.matched_namespace == "mal"
    assert mapping.matched_value == "59978"

    identity = AnimeIdentity(
        "anilist:182255",
        (
            ExternalId("anilist", "182255"),
            ExternalId("mal", "59978"),
            ExternalId("anidb", "18886"),
        ),
        candidate.title,
        (),
        "TV",
        2026,
        10,
        "JP",
        (),
    )
    anime = parse_anime_xml(xml)
    release = Release(
        provider="nekobt",
        title="Frieren S02 Blu-ray batch (synthetic contract fixture)",
        size_bytes=12,
        release_kind=ReleaseKind.BLURAY,
        anime_identity="anilist:182255",
        season_number=2,
        episode_type=EpisodeType.TV,
        is_batch=True,
        files=[
            FileEntry("OP3.mkv", 1),
            FileEntry("ED3.mkv", 1),
            *[
                FileEntry(f"Frieren.S02E{episode:02d}.mkv", 1)
                for episode in range(1, 11)
            ],
        ],
    )
    bindings = tuple(
        EpisodeBinding(880000 + episode, 2, evidence="synthetic verified S02 fixture binding")
        for episode in range(1, 11)
    )
    outcomes = resolve_batch_manifest(
        release, identity, mapping, anime, EpisodeResolver(), bindings=bindings
    )

    assert [item["status"] for item in outcomes] == [
        "NON_EPISODE_EXTRA",
        "NON_EPISODE_EXTRA",
        *("RESOLVED" for _ in range(10)),
    ]
    assert [
        (item.season_number, item.episode_number)
        for item in release.files[2:]
    ] == [(2, episode) for episode in range(1, 11)]
    assert all(item.confidence == 1.0 for item in release.files[2:])
    assert all(item.episode_number is None for item in release.files[:2])
    assert all(item.confidence == 0.0 for item in release.files[:2])

    # The same XML must not map to a candidate carrying another MAL identity.
    wrong_candidate = AniListCandidate(
        anilist_id=182255,
        external_ids=(ExternalId("anilist", "182255"), ExternalId("mal", "56885")),
        title=candidate.title,
    )
    assert map_from_anidb_xml(wrong_candidate, xml) is None


@pytest.mark.parametrize(("filename", "season", "episode"), [
    ("Sousou.no.Frieren.S02E01.mkv", 2, 1),
    ("Sousou no Frieren S2 - 01v2 [SubsPlease].mkv", 2, 1),
    ("Sousou_no_Frieren_-_01_[SubsPlease].mkv", 2, 1),
    ("Frieren - Episode 10 [1080p].mkv", 2, 10),
    ("Frieren - 08 [1080p 10bit].mkv", 2, 8),
    ("Sousou no Frieren 2nd Season - 01 (BD 1080p HEVC Opus).mkv", 2, 1),
    ("Sousou no Frieren 2nd Season - 10 (BD 1080p HEVC Opus).mkv", 2, 10),
    ("[DB]Sousou no Frieren 2nd Season_-_01_(Dual Audio_10bit_BD1080p_x265).mkv", 2, 1),
    ("[DB]Sousou no Frieren 2nd Season_-_10_(Dual Audio_10bit_BD1080p_x265).mkv", 2, 10),
])
def test_manifest_episode_parser_supports_common_episode_filename_styles(filename, season, episode):
    from anime_picker.release_discovery import _parse_manifest_episode

    assert _parse_manifest_episode(filename, expected_season=season) == (episode, None)


def test_multi_video_manifest_without_batch_title_is_classified_as_batch():
    from anime_picker.providers.normalization import normalize_release

    release = normalize_release("nekobt", {
        "title": "[kikuri] Sousou no Frieren 2nd Season (BD 1080p HEVC Opus)",
        "size": 200,
        "filecount": 0,
        "files": [
            {"path": "Sousou no Frieren 2nd Season - 01 (BD 1080p HEVC Opus).mkv", "length": 100},
            {"path": "Sousou no Frieren 2nd Season - 02 (BD 1080p HEVC Opus).mkv", "length": 100},
        ],
    })

    assert release is not None
    assert release.is_batch is True
    assert release.external_ids["batch_classification_evidence"] == "multi_video_file_manifest"
    assert release.external_ids["manifest_declared_file_count"] is None


def test_extras_directory_is_never_treated_as_episode_content():
    from anime_picker.ranking import _is_non_episode_extra

    assert _is_non_episode_extra(
        "Sousou no Frieren 2nd Season/Extras/[DB] Marumaru no Mahou - 13.mkv"
    )
    assert _is_non_episode_extra(
        r"Sousou no Frieren 2nd Season\\Extras\\NCED.mkv"
    )


def test_episode_resolution_outcomes_are_exposed_in_public_report():
    release = Release(
        provider="provider-a", title="Example Season 1", size_bytes=100,
        release_kind=ReleaseKind.WEB, anime_identity="anilist:10",
        season_number=1, episode_type=EpisodeType.TV, episodes=[1],
    )
    release.external_ids["episode_resolution_outcomes"] = [
        {"file_index": 0, "status": "RESOLVED", "season": 1, "episode": 1}
    ]
    report = build_discovery_report(
        [ProviderResult("provider-a", ProviderStatus.OK, items=[release])],
        anime_identity="anilist:10", season_number=1,
    )
    assert report["best_overall"][0]["provider_ids"]["episode_resolution_outcomes"] == [
        {"file_index": 0, "status": "RESOLVED", "season": 1, "episode": 1}
    ]


def test_manifest_episode_parser_rejects_conflicting_explicit_season():
    from anime_picker.release_discovery import _parse_manifest_episode

    assert _parse_manifest_episode("Frieren.S01E01.mkv", expected_season=2) == (
        None, "FILENAME_SEASON_MISMATCH"
    )
    assert _parse_manifest_episode("Frieren S01 - 01.mkv", expected_season=2) == (
        None, "FILENAME_SEASON_MISMATCH"
    )


@pytest.mark.parametrize("filename", [
    "Frieren OP3.mkv",
    "Frieren ED3.mkv",
    "Frieren 2026 1080p 10bit.mkv",
    "Frieren 01 02 1080p.mkv",
])
def test_manifest_episode_parser_does_not_guess_from_extras_or_ambiguous_numbers(filename):
    from anime_picker.release_discovery import _parse_manifest_episode

    assert _parse_manifest_episode(filename, expected_season=2) == (None, None)


def test_manifest_episode_parser_rejects_multiple_db_style_episode_markers():
    from anime_picker.release_discovery import _parse_manifest_episode

    assert _parse_manifest_episode(
        "[DB]Frieren_-_01_-_02_(Dual Audio).mkv", expected_season=2
    ) == (None, "UNPARSEABLE_OR_AMBIGUOUS_FILENAME")
