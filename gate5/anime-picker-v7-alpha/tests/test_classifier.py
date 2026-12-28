from anime_picker.classifier import parse_release_title
from anime_picker.domain import EpisodeType, ReleaseKind


def test_season_episode_phrase_does_not_capture_season_as_episode():
    p = parse_release_title("Example Anime Season 2 Episode 03 WEB-DL")
    assert p.season_number == 2
    assert p.episodes == (3,)
    assert p.release_kind == ReleaseKind.WEB


def test_sxxeyy():
    p = parse_release_title("[Group] Example S02E03 1080p WEB-DL")
    assert (p.season_number, p.episodes) == (2, (3,))


def test_ova_is_not_tv():
    p = parse_release_title("Example OVA S02E01 WEB-DL")
    assert p.episode_type == EpisodeType.OVA


def test_unknown_season_stays_unknown():
    p = parse_release_title("Example Episode 03 WEB-DL")
    assert p.season_number is None
    assert p.episodes == (3,)


def test_range_requires_batch_context():
    p = parse_release_title("Example 01-12 WEB-DL")
    assert p.episodes == ()
    p2 = parse_release_title("Example Batch 01-12 WEB-DL")
    assert p2.episodes == tuple(range(1, 13))
