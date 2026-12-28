from anime_picker.domain import EpisodeType, Release, ReleaseKind
from anime_picker.ranking import build_ranked_report


def r(title, season, ep, size, kind=ReleaseKind.WEB, anime="anilist:1", batch=False):
    return Release(provider="test", title=title, size_bytes=size, release_kind=kind,
                   anime_identity=anime, season_number=season, episode_type=EpisodeType.TV,
                   episodes=[] if ep is None else [ep], is_batch=batch)


def test_seasons_and_anime_identity_do_not_collide():
    items = [r("S1E1", 1, 1, 100), r("S2E1", 2, 1, 50),
             r("Other S1E1", 1, 1, 25, anime="anilist:2")]
    report = build_ranked_report(items, anime_identity="anilist:1")
    assert report["smallest_web_per_episode"]["1:TV:1"]["smallest"]["size_bytes"] == 100
    assert report["smallest_web_per_episode"]["2:TV:1"]["smallest"]["size_bytes"] == 50


def test_smallest_web_never_falls_back_to_bluray():
    items = [r("S1E1 BD", 1, 1, 10, ReleaseKind.BLURAY)]
    report = build_ranked_report(items, anime_identity="anilist:1")
    assert report["smallest_web_per_episode"] == {}


def test_bluray_batch_requires_known_matching_season():
    items = [r("unknown batch", None, None, 10, ReleaseKind.BLURAY, batch=True),
             r("season batch", 1, None, 20, ReleaseKind.BLURAY, batch=True)]
    report = build_ranked_report(items, anime_identity="anilist:1")
    assert report["smallest_bluray_batch"]["size_bytes"] == 20
