from anime_picker.domain import (
    EpisodeKey, EpisodeType, FileEntry, ProviderResult, ProviderStatus,
    Release, ReleaseKind, SeaDexState,
)
from anime_picker.ranking import build_ranked_report


def r(title, season, ep, size, kind=ReleaseKind.WEB, anime="anilist:1", batch=False):
    return Release(provider="test", title=title, size_bytes=size, release_kind=kind,
                   anime_identity=anime, season_number=season, episode_type=EpisodeType.TV,
                   episodes=[] if ep is None else [ep], is_batch=batch)


def test_partial_provider_status_is_degraded_not_operational_failure():
    item = ProviderResult("tsukihime", ProviderStatus.PARTIAL, warnings=["manifest unavailable"])
    report = build_ranked_report([], anime_identity="anilist:1", provider_results=[item])
    diagnostics = report["diagnostics"]
    assert diagnostics["provider_failure_present"] is False
    assert diagnostics["provider_partial_present"] is True


def test_operational_provider_failure_is_reported_separately_from_partial():
    partial = ProviderResult("tsukihime", ProviderStatus.PARTIAL)
    failed = ProviderResult("nekobt", ProviderStatus.UNAVAILABLE)
    report = build_ranked_report(
        [], anime_identity="anilist:1", provider_results=[partial, failed]
    )
    diagnostics = report["diagnostics"]
    assert diagnostics["provider_failure_present"] is True
    assert diagnostics["provider_partial_present"] is True


def test_seasons_and_anime_identity_do_not_collide():
    items = [r("S1E1", 1, 1, 100), r("S2E1", 2, 1, 50),
             r("Other S1E1", 1, 1, 25, anime="anilist:2")]
    report = build_ranked_report(items, anime_identity="anilist:1")
    assert report["smallest_web_per_episode"]["1:TV:1"]["smallest"]["size_bytes"] == 100
    assert report["smallest_web_per_episode"]["2:TV:1"]["smallest"]["size_bytes"] == 50


def test_missing_identity_is_not_a_wildcard():
    items = [r("identified", 1, 1, 100), r("unknown", 1, 1, 1, anime=None)]
    report = build_ranked_report(items, anime_identity="anilist:1")
    assert [x["title"] for x in report["best_overall"]] == ["identified"]
    assert report["diagnostics"]["rejected_candidates"]["identity_missing"] == 1


def test_smallest_web_never_falls_back_to_bluray():
    items = [r("S1E1 BD", 1, 1, 10, ReleaseKind.BLURAY)]
    report = build_ranked_report(items, anime_identity="anilist:1")
    assert report["smallest_web_per_episode"] == {}


def test_bluray_batch_requires_known_matching_season_and_resolved_manifest():
    unknown = r("unknown batch", None, None, 10, ReleaseKind.BLURAY, batch=True)
    resolved = r("season batch", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    resolved.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99, evidence="fixture"),
        FileEntry("S01E02.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=2, confidence=0.99, evidence="fixture"),
    ]
    report = build_ranked_report([unknown, resolved], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"]["size_bytes"] == 20
    assert report["diagnostics"]["batch_rejections"]["unknown_batch_season"] == 1


def test_verified_bluray_batch_is_exposed_as_pack_and_episode_files():
    batch = r("complete S02 Blu-ray batch", 2, None, 30, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S02E01.mkv", 10, season_number=2, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=1.0, evidence="Episode Resolver"),
        FileEntry("S02E02.mkv", 20, season_number=2, episode_type=EpisodeType.TV,
                  episode_number=2, confidence=1.0, evidence="Episode Resolver"),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1", season_number=2)
    assert [item["title"] for item in report["bluray_batches"]] == [
        "complete S02 Blu-ray batch"
    ]
    assert [(item["episode"], item["smallest"]["size_bytes"])
            for item in report["episode_choices"]] == [(1, 10), (2, 20)]


def test_multiseason_batch_is_rejected():
    batch = r("mixed batch", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_number=1),
        FileEntry("S02E01.mkv", 10, season_number=2, episode_number=1),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["multi_season_or_mismatched_batch"] == 1


def test_unresolved_batch_manifest_is_rejected():
    batch = r("unresolved batch", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [FileEntry("unknown.mkv", 20, season_number=None)]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None


def test_identical_hashes_deduplicate_and_preserve_provenance():
    a = r("Release S01E01 WEB", 1, 1, 100)
    b = r("Release S01E01 WEB", 1, 1, 100)
    a.info_hash = "a" * 40
    b.info_hash = "a" * 40
    b.provider = "provider-b"
    b.page_url = "https://provider-b.example/release"
    report = build_ranked_report([a, b], anime_identity="anilist:1")
    assert report["diagnostics"]["deduplicated_candidates"] == 1
    assert report["best_overall"][0]["source_providers"] == ["provider-b", "test"]
    assert report["best_overall"][0]["source_urls"] == ["https://provider-b.example/release"]


def test_btih_conflicts_expose_both_source_records_without_merging():
    first = r("NekoBT release", 2, None, 100, ReleaseKind.BLURAY)
    first.provider = "nekobt"
    first.info_hash = "c" * 40
    first.provider_ids = {"nekobt": "source-1"}
    first.page_url = "https://nekobt.example/source-1"

    second = r("TsukiHime release", 2, None, 200, ReleaseKind.BLURAY)
    second.provider = "tsukihime"
    second.info_hash = "c" * 40
    second.provider_ids = {"tsukihime": "source-2"}
    second.page_url = "https://tsukihime.example/source-2"

    report = build_ranked_report([first, second], anime_identity="anilist:1")
    diagnostics = report["diagnostics"]
    assert diagnostics["deduplicated_candidates"] == 0
    assert diagnostics["after_deduplication"] == 2
    assert len(diagnostics["deduplication_conflict_details"]) == 1

    conflict = diagnostics["deduplication_conflict_details"][0]
    assert conflict["info_hash"] == "c" * 40
    assert conflict["conflicting_fields"] == ["size_bytes"]
    assert conflict["action"] == "kept_separate"
    assert conflict["kept_record"]["provider"] == "nekobt"
    assert conflict["kept_record"]["provider_ids"] == {"nekobt": "source-1"}
    assert conflict["separate_record"]["provider"] == "tsukihime"
    assert conflict["separate_record"]["provider_ids"] == {"tsukihime": "source-2"}
    assert conflict["separate_record"]["size_bytes"] == 200


def test_different_hashes_are_never_collapsed_by_title():
    a = r("Same title S01E01 WEB", 1, 1, 100)
    b = r("Same title S01E01 WEB", 1, 1, 100)
    a.info_hash = "a" * 40
    b.info_hash = "b" * 40
    report = build_ranked_report([a, b], anime_identity="anilist:1")
    assert len(report["best_overall"]) == 2


def test_seadex_state_is_retained_and_explained():
    best = r("best", 1, 1, 100)
    alt = r("alt", 1, 2, 100)
    unmuxed = r("unmuxed", 1, 3, 100)
    best.seadex_state = SeaDexState.BEST
    alt.seadex_state = SeaDexState.ALT
    unmuxed.seadex_state = SeaDexState.UNMUXED
    report = build_ranked_report([unmuxed, alt, best], anime_identity="anilist:1")
    assert [x["seadex_state"] for x in report["best_overall"]] == ["BEST", "ALT", "UNMUXED"]
    assert "requires processing" in report["best_overall"][2]["ranking_explanation"]


def test_zero_size_cannot_win():
    items = [r("zero", 1, 1, 0), r("valid", 1, 1, 10)]
    report = build_ranked_report(items, anime_identity="anilist:1")
    assert report["smallest_web_per_episode"]["1:TV:1"]["smallest"]["title"] == "valid"
    assert report["diagnostics"]["rejected_candidates"]["invalid_size"] == 1


def test_batch_with_known_season_but_unresolved_episode_is_rejected():
    batch = r("unresolved episode batch", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("unknown-episode.mkv", 20, season_number=1, episode_type=EpisodeType.TV)
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["unresolved_batch_file_episode"] == 1


def test_explicit_absolute_episode_keys_do_not_collide():
    a = r("episode one absolute 13", 1, 1, 100)
    b = r("episode one absolute 25", 1, 1, 90)
    a.resolved_episode_keys = [EpisodeKey("anilist:1", 1, EpisodeType.TV, 1, 13)]
    b.resolved_episode_keys = [EpisodeKey("anilist:1", 1, EpisodeType.TV, 1, 25)]
    report = build_ranked_report([a, b], anime_identity="anilist:1")
    assert "1:TV:1:abs13" in report["smallest_web_per_episode"]
    assert "1:TV:1:abs25" in report["smallest_web_per_episode"]



def test_malformed_release_size_is_rejected_without_crashing():
    malformed = r("bad size", 1, 1, 10)
    malformed.size_bytes = "not-an-integer"
    valid = r("valid size", 1, 1, 20)
    report = build_ranked_report([malformed, valid], anime_identity="anilist:1")
    assert report["smallest_web_per_episode"]["1:TV:1"]["smallest"]["title"] == "valid size"
    assert report["diagnostics"]["rejected_candidates"]["invalid_size"] == 1


def test_malformed_batch_file_size_is_rejected_without_crashing():
    batch = r("bad manifest", 1, None, 100, ReleaseKind.BLURAY, batch=True)
    batch.files = [FileEntry(
        "S01E01.mkv", "unknown", season_number=1,
        episode_type=EpisodeType.TV, episode_number=1,
    )]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["rejected_candidates"]["invalid_batch_file_size"] == 1


def test_seeder_metadata_does_not_affect_release_ranking():
    unavailable_count = r("bad seeders", 1, 1, 10)
    unavailable_count.seeders = "many"
    reported_count = r("known seeders", 1, 1, 10)
    reported_count.seeders = 500
    report = build_ranked_report(
        [reported_count, unavailable_count], anime_identity="anilist:1"
    )
    assert report["smallest_web_per_episode"]["1:TV:1"]["smallest"]["title"] == "bad seeders"


def test_unknown_episode_type_does_not_create_episode_winner():
    item = r("untyped episode", 1, 1, 10)
    item.episode_type = EpisodeType.UNKNOWN
    report = build_ranked_report([item], anime_identity="anilist:1")
    assert report["smallest_web_per_episode"] == {}
    assert report["best_overall"][0]["title"] == "untyped episode"


def test_batch_manifest_with_different_season_is_rejected():
    batch = r("wrong season manifest", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S02E01.mkv", 20, season_number=2,
                  episode_type=EpisodeType.TV, episode_number=1),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["multi_season_or_mismatched_batch"] == 1



def test_hashless_exact_fingerprint_deduplicates_across_providers_only():
    first = r("Same release S01E01 WEB-DL", 1, 1, 100)
    second = r("Same release S01E01 WEB-DL", 1, 1, 100)
    second.provider = "provider-b"
    second.page_url = "https://provider-b.example/item"
    different_size = r("Same release S01E01 WEB-DL", 1, 1, 101)
    report = build_ranked_report(
        [first, second, different_size], anime_identity="anilist:1"
    )
    assert report["diagnostics"]["deduplicated_candidates"] == 1
    assert report["diagnostics"]["eligible_candidates"] == 2
    merged = next(item for item in report["best_overall"] if item["size_bytes"] == 100)
    assert merged["source_providers"] == ["provider-b", "test"]
    assert merged["source_urls"] == ["https://provider-b.example/item"]



def test_malformed_episode_values_are_rejected_after_safe_dedup_fingerprinting():
    malformed = r("mixed episode metadata", 1, 1, 10)
    malformed.episodes = [1, "not-an-episode"]
    report = build_ranked_report([malformed], anime_identity="anilist:1")
    assert report["best_overall"] == []
    assert report["diagnostics"]["rejected_candidates"]["invalid_episode_number"] == 1


def test_non_string_info_hash_is_treated_as_missing_hash():
    item = r("valid release", 1, 1, 10)
    item.info_hash = 123
    report = build_ranked_report([item], anime_identity="anilist:1")
    assert report["best_overall"][0]["title"] == "valid release"
    assert report["diagnostics"]["deduplicated_candidates"] == 0



def test_deduplication_preserves_verified_seadex_state_from_duplicate_source():
    for with_hash in (False, True):
        first = r("Same release S01E01 WEB-DL", 1, 1, 100)
        second = r("Same release S01E01 WEB-DL", 1, 1, 100)
        second.provider = "seadex-metadata"
        second.seadex_state = SeaDexState.BEST
        if with_hash:
            first.info_hash = second.info_hash = "c" * 40
        report = build_ranked_report([first, second], anime_identity="anilist:1")
        assert report["best_overall"][0]["seadex_state"] == "BEST"



def test_batch_file_episode_metadata_without_resolver_confidence_is_not_eligible():
    batch = r("unconfirmed file mapping", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry(
            "S01E01.mkv", 20, season_number=1,
            episode_type=EpisodeType.TV, episode_number=1,
            confidence=0.0, evidence="provider metadata only",
        )
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["unconfirmed_batch_file_episode_mapping"] == 1



def test_episode_types_remain_isolated_for_the_same_season_and_number():
    tv = r("TV episode", 1, 1, 100)
    special = r("Special episode", 1, 1, 50)
    special.episode_type = EpisodeType.SPECIAL
    report = build_ranked_report([tv, special], anime_identity="anilist:1")
    assert report["smallest_web_per_episode"]["1:TV:1"]["smallest"]["title"] == "TV episode"
    assert report["smallest_web_per_episode"]["1:SPECIAL:1"]["smallest"]["title"] == "Special episode"


def test_best_overall_uses_documented_lexicographic_priority():
    best_other = r("SeaDex best other", 1, 1, 900, ReleaseKind.OTHER)
    best_web = r("SeaDex best web", 1, 2, 800, ReleaseKind.WEB)
    alt_bluray = r("SeaDex alt bluray", 1, 3, 1, ReleaseKind.BLURAY)
    best_other.seadex_state = SeaDexState.BEST
    best_web.seadex_state = SeaDexState.BEST
    alt_bluray.seadex_state = SeaDexState.ALT

    # SeaDex state outranks release kind; within a state, release kind outranks
    # file size. Seeder metadata is deliberately ignored.
    best_other.seeders = 10000
    best_web.seeders = 0
    report = build_ranked_report(
        [alt_bluray, best_web, best_other], anime_identity="anilist:1"
    )
    assert [item["title"] for item in report["best_overall"]] == [
        "SeaDex best web", "SeaDex best other", "SeaDex alt bluray"
    ]


def test_best_overall_ignores_seeders_and_uses_size_within_same_quality_and_kind():
    high_seeders_large = r("high seeders larger", 1, 1, 200, ReleaseKind.WEB)
    low_seeders_small = r("low seeders smaller", 1, 2, 100, ReleaseKind.WEB)
    high_seeders_large.seeders = 2000
    low_seeders_small.seeders = 0
    report = build_ranked_report(
        [high_seeders_large, low_seeders_small], anime_identity="anilist:1"
    )
    assert [item["title"] for item in report["best_overall"]] == [
        "low seeders smaller", "high seeders larger"
    ]


def test_all_known_episode_types_have_independent_episode_pools():
    episode_types = [
        EpisodeType.TV,
        EpisodeType.SPECIAL,
        EpisodeType.OVA,
        EpisodeType.ONA,
        EpisodeType.MOVIE,
    ]
    releases = []
    for index, episode_type in enumerate(episode_types):
        item = r(f"{episode_type.value} candidate", 1, 1, 100 + index)
        item.episode_type = episode_type
        releases.append(item)

    report = build_ranked_report(releases, anime_identity="anilist:1")
    winners = report["smallest_web_per_episode"]
    assert len(winners) == len(episode_types)
    for episode_type in episode_types:
        key = f"1:{episode_type.value}:1"
        assert winners[key]["smallest"]["title"] == f"{episode_type.value} candidate"



def test_batch_manifest_rejects_size_sum_mismatch():
    batch = r("incomplete manifest", 1, None, 30, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99),
        FileEntry("S01E02.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=2, confidence=0.99),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["manifest_size_mismatch"] == 1


def test_batch_manifest_requires_contiguous_offsets_when_offsets_are_supplied():
    batch = r("bad offsets", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99, offset_bytes=0),
        FileEntry("S01E02.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=2, confidence=0.99, offset_bytes=11),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["noncontiguous_manifest_offsets"] == 1


def test_batch_manifest_rejects_partially_missing_offsets():
    batch = r("partial offsets", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99, offset_bytes=0),
        FileEntry("S01E02.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=2, confidence=0.99),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["incomplete_manifest_offsets"] == 1


def test_op_ed_assets_are_not_required_to_have_episode_mapping():
    batch = r("complete S01 batch", 1, None, 30, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("Show.S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99, offset_bytes=0),
        FileEntry("Show.S01E02.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=2, confidence=0.99, offset_bytes=10),
        FileEntry("Show.OP3.mkv", 5, offset_bytes=20),
        FileEntry("Show.ED3.mkv", 5, offset_bytes=25),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"]["title"] == "complete S01 batch"
    assert report["diagnostics"]["unresolved_batch_files"] == 0


def test_batch_manifest_rejects_nonzero_first_offset():
    batch = r("offset starts late", 1, None, 10, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99, offset_bytes=5),
    ]
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["noncontiguous_manifest_offsets"] == 1



def test_public_report_never_exposes_raw_provider_payload_or_private_magnets():
    item = r("safe report", 1, 1, 100)
    item.external_ids = {
        "raw": {
            "id": "123",
            "magnet": "magnet:?xt=urn:btih:" + "a" * 40,
            "private_magnet": "magnet:?xt=urn:btih:" + "b" * 40 + "&tr=private",
            "api_key": "do-not-expose",
        },
        "raw_episode_ids": [1001],
        "raw_media_id": "s462",
        "detail_enriched": True,
    }
    item.provider_ids = {"nekobt": "123"}
    item.magnet = "magnet:?xt=urn:btih:" + "a" * 40
    item.torrent_file_url = "https://provider.example/files/123.torrent"
    report = build_ranked_report([item], anime_identity="anilist:1")
    public_ids = report["best_overall"][0]["provider_ids"]
    assert public_ids == {
        "raw_episode_ids": [1001],
        "raw_media_id": "s462",
        "detail_enriched": True,
        "nekobt": "123",
    }
    serialized = repr(report)
    assert "private_magnet" not in serialized
    assert "do-not-expose" not in serialized
    assert "magnet:?xt=urn:btih:" + "a" * 40 in serialized
    assert "magnet:?xt=urn:btih:" + "b" * 40 not in serialized
    assert "https://provider.example/files/123.torrent" in serialized


def test_batch_manifest_rejects_declared_file_count_mismatch():
    batch = r("partial manifest", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99, evidence="fixture"),
        FileEntry("S01E02.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=2, confidence=0.99, evidence="fixture"),
    ]
    # Provider declared three files, but only two were returned. The byte
    # sum happens to match, so count validation must independently reject it.
    batch.external_ids["manifest_declared_file_count"] = 3
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["incomplete_manifest_file_count"] == 1


def test_batch_manifest_rejects_invalid_declared_file_count():
    batch = r("invalid manifest count", 1, None, 10, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry("S01E01.mkv", 10, season_number=1, episode_type=EpisodeType.TV,
                  episode_number=1, confidence=0.99, evidence="fixture"),
    ]
    batch.external_ids["manifest_declared_file_count"] = True
    report = build_ranked_report([batch], anime_identity="anilist:1")
    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["invalid_manifest_declared_file_count"] == 1



def test_batch_manifest_rejects_duplicate_resolved_episode_keys():
    batch = r("duplicate episode mapping", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry(
            "Show.S01E01.mkv", 10, season_number=1,
            episode_type=EpisodeType.TV, episode_number=1,
            confidence=0.99, evidence="Episode Resolver",
        ),
        FileEntry(
            "Show.Episode-01-copy.mkv", 10, season_number=1,
            episode_type=EpisodeType.TV, episode_number=1, absolute_number=99,
            confidence=0.99, evidence="Episode Resolver",
        ),
    ]

    report = build_ranked_report([batch], anime_identity="anilist:1")

    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["duplicate_batch_file_episode_mapping"] == 1


def test_batch_manifest_rejects_mixed_episode_types():
    batch = r("mixed episode types", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    batch.files = [
        FileEntry(
            "Show.S01E01.mkv", 10, season_number=1,
            episode_type=EpisodeType.TV, episode_number=1,
            confidence=0.99, evidence="Episode Resolver",
        ),
        FileEntry(
            "Show.Special-01.mkv", 10, season_number=1,
            episode_type=EpisodeType.SPECIAL, episode_number=1,
            confidence=0.99, evidence="Episode Resolver",
        ),
    ]

    report = build_ranked_report([batch], anime_identity="anilist:1")

    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"]["mixed_batch_episode_types"] == 1


def test_same_btih_merges_provider_release_kind_misclassification():
    from anime_picker.deduplication import deduplicate_releases

    blu_ray = r("Kikuri BD 1080p", 2, None, 100, ReleaseKind.BLURAY, batch=True)
    mislabeled = r("Kikuri BD 1080p", 2, None, 100, ReleaseKind.OTHER, batch=True)
    blu_ray.provider = "nekobt"
    mislabeled.provider = "animetosho_new"
    blu_ray.info_hash = mislabeled.info_hash = "d" * 40

    report = deduplicate_releases([blu_ray, mislabeled])

    assert report.duplicate_count == 1
    assert len(report.releases) == 1
    assert report.releases[0].release_kind == ReleaseKind.BLURAY
    assert report.releases[0].source_providers == ["animetosho_new", "nekobt"]


def test_diagnostics_explain_bluray_kind_and_provider_coverage():
    bd = r("Blu-ray batch", 1, None, 20, ReleaseKind.BLURAY, batch=True)
    bd.files = [FileEntry("S01E01.mkv", 20, season_number=1,
        episode_type=EpisodeType.TV, episode_number=1, confidence=0.99)]
    web = r("WEB episode", 1, 1, 10, ReleaseKind.WEB)
    other = r("Unclassified release", 1, 2, 15, ReleaseKind.OTHER)
    report = build_ranked_report([bd, web, other], anime_identity="anilist:1")
    diag = report["diagnostics"]
    assert diag["release_kind_counts"] == {"BLURAY": 1, "WEB": 1, "OTHER": 1}
    assert diag["eligible_release_kind_counts"]["BLURAY"] == 1
    assert diag["bluray_diagnostics"]["batch_candidates"] == 1
    assert diag["bluray_diagnostics"]["accepted_batch_candidates"] == 1
    assert diag["provider_release_kind_counts"]["test"]["WEB"] == 1
