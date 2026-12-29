from anime_picker.domain import Release, FileEntry, EpisodeType, ReleaseKind, SeaDexState
from anime_picker.episode_choices import episode_choices, resolution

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

    assert rows[0]["recommended"]["title"] == "Small 1080p"
    assert "seeders" not in rows[0]["recommended"]
    assert all("seeders" not in item for item in rows[0]["alternatives"])
