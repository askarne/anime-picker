import base64

from anime_picker.providers.normalization import normalize_release


def test_base32_btih_is_canonicalized_to_hex():
    digest = bytes(range(20))
    base32_hash = base64.b32encode(digest).decode("ascii").lower().rstrip("=")
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": 100,
        "btih": base32_hash,
    })
    assert release is not None
    assert release.info_hash == digest.hex()
    assert release.magnet.endswith(digest.hex())


def test_magnet_hash_is_used_when_explicit_hash_is_absent():
    digest = bytes(range(20)).hex()
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": 100,
        "magnet": f"magnet:?xt=urn:btih:{digest}",
    })
    assert release is not None
    assert release.info_hash == digest


def test_conflicting_magnet_is_not_exposed():
    first = "a" * 40
    second = "b" * 40
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": 100,
        "btih": first,
        "magnet": f"magnet:?xt=urn:btih:{second}",
    })
    assert release is not None
    assert release.info_hash == first
    assert release.magnet == ""



def test_file_manifest_normalization_does_not_trust_boolean_or_fractional_numbers():
    release = normalize_release("provider-a", {
        "title": "Example Season 1 BluRay Batch",
        "size": 1000,
        "batch": True,
        "files": [
            {
                "path": "bad.mkv",
                "size": True,
                "season": True,
                "episode": 1.5,
            }
        ],
    })
    assert release is not None
    assert len(release.files) == 1
    assert release.files[0].size_bytes == 0
    assert release.files[0].season_number is None
    assert release.files[0].episode_number is None



def test_release_size_and_seeders_reject_boolean_numeric_values():
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "size": True,
        "seeders": True,
    })
    assert release is not None
    assert release.size_bytes == 0
    assert release.seeders == 0


def test_nekobt_detail_file_length_is_normalized_as_bytes():
    release = normalize_release("nekobt", {
        "id": "123",
        "title": "[Group] Example Season 1 BluRay Batch",
        "filesize": "5000",
        "batch": True,
        "files": [
            {
                "path": "Example.S01E01.mkv",
                "length": 2500,
                "offset": 0,
            }
        ],
    })
    assert release is not None
    assert release.files[0].path == "Example.S01E01.mkv"
    assert release.files[0].size_bytes == 2500
    # Provider file lists are descriptive; Gate 5 must still resolve the episode.
    assert release.files[0].confidence == 0.0


def test_nekobt_detail_file_offsets_are_preserved_as_nonnegative_bytes():
    release = normalize_release("nekobt", {
        "id": "13161015825677",
        "title": "[Group] Example S02 BluRay Batch",
        "filesize": "6107202578",
        "batch": True,
        "files": [
            {"path": "Example.S02E01.mkv", "length": 2500, "offset": 0},
            {"path": "Example.S02E02.mkv", "length": 3000, "offset": 2500},
            {"path": "Example.OP3.mkv", "length": 100, "offset": 5500},
        ],
    })
    assert release is not None
    assert [item.offset_bytes for item in release.files] == [0, 2500, 5500]


def test_invalid_nekobt_file_offsets_remain_unknown():
    release = normalize_release("nekobt", {
        "title": "Example batch",
        "files": [
            {"path": "negative.mkv", "length": 100, "offset": -1},
            {"path": "boolean.mkv", "length": 100, "offset": True},
            {"path": "fractional.mkv", "length": 100, "offset": 1.5},
        ],
    })
    assert release is not None
    assert [item.offset_bytes for item in release.files] == [None, None, None]


def test_string_false_batch_flag_is_not_treated_as_true():
    release = normalize_release("nekobt", {
        "title": "Example S01E01 WEB-DL",
        "size": 100,
        "batch": "false",
    })
    assert release is not None
    assert release.is_batch is False


def test_release_page_url_never_points_to_torrent_download():
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "url": "https://tracker.example/download/123.torrent",
        "torrent_file_url": "https://tracker.example/download/123.torrent",
    })
    assert release is not None
    assert release.page_url == ""
    assert release.source_urls == []
    assert release.torrent_file_url == "https://tracker.example/download/123.torrent"


def test_release_page_url_is_kept_when_distinct_from_torrent_download():
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "url": "https://tracker.example/torrent/123",
        "torrent_file_url": "https://tracker.example/download/123.torrent",
    })
    assert release is not None
    assert release.page_url == "https://tracker.example/torrent/123"
    assert release.source_urls == ["https://tracker.example/torrent/123"]



def test_release_page_url_uses_provider_source_url_aliases():
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "source_url": "https://tracker.example/torrent/123",
    })
    assert release is not None
    assert release.page_url == "https://tracker.example/torrent/123"
    assert release.source_urls == ["https://tracker.example/torrent/123"]


def test_release_page_url_preserves_multiple_explicit_source_urls():
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "source_urls": [
            "https://tracker.example/torrent/123",
            "https://mirror.example/details/123",
            "https://tracker.example/download/123.torrent",
        ],
    })
    assert release is not None
    assert release.page_url == "https://tracker.example/torrent/123"
    assert release.source_urls == [
        "https://tracker.example/torrent/123",
        "https://mirror.example/details/123",
    ]


def test_release_page_url_accepts_torrent_url_only_when_it_is_a_page():
    release = normalize_release("animetosho_new", {
        "title": "Example S01E01 WEB-DL",
        "torrent_url": "https://feed.example/torrent/123",
    })
    assert release is not None
    assert release.page_url == "https://feed.example/torrent/123"


def test_release_page_url_rejects_download_aliases():
    release = normalize_release("provider-a", {
        "title": "Example S01E01 WEB-DL",
        "download_url": "https://tracker.example/download/123",
        "torrent_file_url": "https://tracker.example/download/123",
    })
    assert release is not None
    assert release.page_url == ""
    assert release.source_urls == []

def test_nekobt_native_id_generates_documented_source_page():
    release = normalize_release("nekobt", {
        "id": 123456,
        "title": "[Group] Example S01E01 WEB-DL",
        "filesize": 100,
        "download_url": "https://nekobt.to/torrents/123456/download",
    })
    assert release is not None
    assert release.page_url == "https://nekobt.to/torrents/123456"
    assert release.source_urls == ["https://nekobt.to/torrents/123456"]
    assert release.torrent_file_url == "https://nekobt.to/torrents/123456/download"

def test_tsukihime_source_shortcut_uses_documented_upstream_tracker_id():
    cases = [
        (1, "https://tsukihime.org/view/.n12345"),
        (2, "https://tsukihime.org/view/.s12345"),
        (3, "https://tsukihime.org/view/.k12345"),
    ]
    for main_source, expected in cases:
        release = normalize_release("tsukihime", {
            "id": 9001,
            "main_source": main_source,
            "source_id": 12345,
            "title": "[Group] Example S01E01 WEB-DL",
            "size": 100,
        })
        assert release is not None
        assert release.page_url == expected
        assert release.source_urls == [expected]


def test_tsukihime_does_not_use_internal_id_as_upstream_source_id():
    release = normalize_release("tsukihime", {
        "id": 9001,
        "main_source": 1,
        "title": "[Group] Example S01E01 WEB-DL",
        "size": 100,
    })
    assert release is not None
    assert release.page_url == ""


def test_tsukihime_unknown_source_type_does_not_create_source_shortcut():
    release = normalize_release("tsukihime", {
        "id": 9001,
        "main_source": 9,
        "source_id": 12345,
        "title": "[Group] Example S01E01 WEB-DL",
        "size": 100,
    })
    assert release is not None
    assert release.page_url == ""

