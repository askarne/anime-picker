from dataclasses import replace
from pathlib import Path

import pytest

from anime_picker.domain import EpisodeType, ExternalId
from anime_picker.identity import AnimeIdentity
from anime_picker.providers.anilist import AniListTitle
from anime_picker.providers.anidb import parse_anime_xml, AniDBIdentityMapping
from anime_picker.episode_resolver import (
    EpisodeResolver, EpisodeQuery, EpisodeBinding, EpisodeResolutionStatus as S,
)

XML = (Path(__file__).parent / "fixtures/anidb/anime.xml").read_bytes()


@pytest.fixture
def data():
    anime = parse_anime_xml(XML)
    identity = AnimeIdentity("anilist:21", (ExternalId("anilist", "21"), ExternalId("mal", "777")),
                             AniListTitle(romaji="Fixture"), (), "TV", 2021, 3, "JP", ())
    mapping = AniDBIdentityMapping(21, 12345, "mal", "777", "exact resource")
    return identity, mapping, anime


def run(data, **kwargs):
    identity, mapping, anime = data
    return EpisodeResolver().resolve(identity, mapping, anime,
        EpisodeQuery("anilist:21", EpisodeType.TV, **kwargs))


def test_regular_episode_resolves_without_inventing_season(data):
    result = run(data, episode_number=1)
    assert result.status == S.RESOLVED
    assert result.resolved.episode.anidb_episode_id == 90001
    assert result.resolved.key.season_number is None
    assert result.resolved.key.absolute_number is None


def test_special_does_not_collide_with_regular(data):
    identity, mapping, anime = data
    result = EpisodeResolver().resolve(identity, mapping, anime,
        EpisodeQuery("anilist:21", EpisodeType.SPECIAL, anidb_episode_id=90003))
    assert result.status == S.RESOLVED
    assert result.resolved.key.episode_type == EpisodeType.SPECIAL


def test_no_implicit_season_or_absolute(data):
    assert run(data, episode_number=1, season_number=1).status == S.NO_MATCH
    assert run(data, absolute_number=1).status == S.NO_MATCH


def test_explicit_binding(data):
    identity, mapping, anime = data
    q = EpisodeQuery("anilist:21", EpisodeType.TV, season_number=2, absolute_number=13)
    result = EpisodeResolver().resolve(identity, mapping, anime, q,
        bindings=(EpisodeBinding(90001, 2, 13, "verified mapping"),))
    assert result.status == S.RESOLVED
    assert result.resolved.key.season_number == 2
    assert result.resolved.key.absolute_number == 13


def test_ambiguous_duplicate_number(data):
    identity, mapping, anime = data
    duplicate = replace(anime.episodes[0], anidb_episode_id=99999)
    result = run((identity, mapping, replace(anime, episodes=anime.episodes + (duplicate,))), episode_number=1)
    assert result.status == S.AMBIGUOUS
    assert len(result.candidates) == 2
    assert result.resolved is None


def test_identity_mismatch_rejected(data):
    identity, mapping, anime = data
    assert run((identity, replace(mapping, anilist_id=22), anime), episode_number=1).status == S.UNVERIFIED_IDENTITY
    assert run((identity, replace(mapping, anidb_id=99), anime), episode_number=1).status == S.UNVERIFIED_IDENTITY
    assert run((identity, replace(mapping, matched_value="888"), anime), episode_number=1).status == S.UNVERIFIED_IDENTITY


def test_related_anime_not_merged(data):
    identity, mapping, anime = data
    result = EpisodeResolver().resolve(identity, mapping, anime,
        EpisodeQuery("anilist:22", EpisodeType.TV, episode_number=1))
    assert result.status == S.UNVERIFIED_IDENTITY


@pytest.mark.parametrize("kwargs", [{}, {"episode_number": 0}, {"episode_number": True},
                                    {"episode_number": -1}, {"season_number": 0, "episode_number": 1}])
def test_invalid_query(data, kwargs):
    assert run(data, **kwargs).status == S.INVALID_QUERY


def test_duplicate_bindings_rejected(data):
    identity, mapping, anime = data
    q = EpisodeQuery("anilist:21", EpisodeType.TV, episode_number=1)
    b = EpisodeBinding(90001, 1, 1, "source")
    assert EpisodeResolver().resolve(identity, mapping, anime, q, bindings=(b, b)).status == S.INVALID_QUERY


@pytest.mark.parametrize("kind", ["OVA", "ONA", "MOVIE"])
def test_regular_episode_uses_anime_format(data, kind):
    identity, mapping, anime = data
    anime = replace(anime, anime_type=kind)
    result = EpisodeResolver().resolve(identity, mapping, anime,
        EpisodeQuery("anilist:21", EpisodeType(kind), episode_number=1))
    assert result.status == S.RESOLVED
    assert result.resolved.key.episode_type == EpisodeType(kind)
    assert result.resolved.episode.episode_type == EpisodeType.TV


def test_special_prefix_preserves_raw_and_number():
    payload = XML.replace(b'<epno type="2">1</epno>', b'<epno type="2">S1</epno>')
    anime = parse_anime_xml(payload)
    ep = next(e for e in anime.episodes if e.anidb_episode_id == 90003)
    assert ep.episode_number_raw == "S1"
    assert ep.episode_number == 1
