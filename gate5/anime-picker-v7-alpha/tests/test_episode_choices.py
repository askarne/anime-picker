from anime_picker.domain import Release, FileEntry, EpisodeType, ReleaseKind, SeaDexState
from anime_picker.episode_choices import episode_choices, resolution
from anime_picker.providers.normalization import normalize_release

def test_quality_size_and_batch_alternatives():
    def release(title, size, state=SeaDexState.NONE):
        return Release("test", title, size, ReleaseKind.WEB, "anilist:1", 2,
                       EpisodeType.TV, [1], seadex_state=state)
    best = release("Best 1080p", 1000, SeaDexState.BEST)
    small = release("Small 720p", 100)
    batch = release("Batch 1080p", 5000)
    batch.is_batch = True
    batch.files = [FileEntry("S02E01.mkv", 80, 2, EpisodeType.TV, 1, confidence=1)]
    rows = episode_choices([best, small, batch], "anilist:1", 2)
    assert len(rows) == 1
    assert rows[0]["release_kind"] == "WEB"
    assert rows[0]["recommended"]["title"] == best.title
    assert rows[0]["smallest"]["size_bytes"] == 80
    assert rows[0]["smallest"]["torrent_size_bytes"] == 5000
    assert len(rows[0]["alternatives"]) == 2

def test_season_identity_and_unknown_resolution():
    r = Release("test", "Title", 100, ReleaseKind.WEB, "anilist:1", 1, EpisodeType.TV, [1])
    assert episode_choices([r], "anilist:2") == []
    assert episode_choices([r], "anilist:1", 2) == []
    assert resolution("Title") is None
    assert resolution("720p 1080p") is None
    assert resolution("Title 1080p") == 1080


def test_seeder_counts_do_not_affect_episode_recommendation_or_output():
    small = Release("provider-a", "Small 1080p", 100, ReleaseKind.WEB,
                    "anilist:1", 2, EpisodeType.TV, [1], seeders=0)
    large = Release("provider-b", "Large 1080p", 200, ReleaseKind.WEB,
                    "anilist:1", 2, EpisodeType.TV, [1], seeders=9999)

    rows = episode_choices([large, small], "anilist:1", 2)

    assert rows[0]["smallest"]["title"] == "Small 1080p"
    assert "seeders" not in rows[0]["smallest"]
    assert all("seeders" not in item for item in rows[0]["alternatives"])



def test_web_and_bluray_are_separate_episode_categories_and_smallest_is_primary():
    web_large = Release("web-a", "WEB 1080p", 900, ReleaseKind.WEB,
                        "anilist:1", 2, EpisodeType.TV, [1])
    web_small = Release("web-b", "WEB 720p", 300, ReleaseKind.WEB,
                        "anilist:1", 2, EpisodeType.TV, [1])
    bluray_large = Release("bd-a", "BD 1080p", 1500, ReleaseKind.BLURAY,
                           "anilist:1", 2, EpisodeType.TV, [1])
    bluray_small = Release("bd-b", "BD 1080p compact", 700, ReleaseKind.BLURAY,
                           "anilist:1", 2, EpisodeType.TV, [1])
    rows = episode_choices(
        [web_large, bluray_large, web_small, bluray_small], "anilist:1", 2
    )
    assert [(row["release_kind"], row["smallest"]["title"]) for row in rows] == [
        ("WEB", "WEB 720p"),
        ("BLURAY", "BD 1080p compact"),
    ]
    assert [row["title"] for row in rows[0]["alternatives"]] == ["WEB 1080p"]
    assert [row["title"] for row in rows[1]["alternatives"]] == ["BD 1080p"]


def test_episode_choices_expose_normalized_magnet_and_torrent_file_url():
    release = Release("test", "Title 1080p", 100, ReleaseKind.WEB,
                      "anilist:1", 2, EpisodeType.TV, [1],
                      magnet="magnet:?xt=urn:btih:" + "a" * 40,
                      torrent_file_url="https://provider.example/123.torrent")
    row = episode_choices([release], "anilist:1", 2)[0]["smallest"]
    assert row["magnet"] == "magnet:?xt=urn:btih:" + "a" * 40
    assert row["torrent_file_url"] == "https://provider.example/123.torrent"



def test_normalization_keeps_only_explicit_public_torrent_download_url_and_magnet():
    release = normalize_release("test", {
        "title": "Example Anime S02E03 1080p",
        "info_hash": "a" * 40,
        "magnet_uri": "magnet:?xt=urn:btih:" + "a" * 40,
        "download_url": "https://provider.example/torrents/3.torrent",
    })
    assert release is not None
    assert release.magnet == "magnet:?xt=urn:btih:" + "a" * 40
    assert release.torrent_file_url == "https://provider.example/torrents/3.torrent"

    unsafe = normalize_release("test", {
        "title": "Example Anime S02E03 1080p",
        "download_url": "https://user:secret@provider.example/private.torrent",
    })
    assert unsafe is not None
    assert unsafe.torrent_file_url == ""
