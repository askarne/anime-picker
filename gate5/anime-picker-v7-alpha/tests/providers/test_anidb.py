from pathlib import Path

import httpx
import pytest

from anime_picker.domain import EpisodeType, ExternalId, ProviderStatus
from anime_picker.providers import AniDBProvider, map_from_anidb_xml, parse_anime_xml
from anime_picker.providers.anilist import AniListCandidate, AniListTitle

FIXTURE = Path(__file__).parents[1] / "fixtures" / "anidb" / "anime.xml"
XML = FIXTURE.read_bytes()


class FakeTime:
    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def clock(self):
        return self.now

    async def sleep(self, delay):
        self.sleeps.append(delay)
        self.now += delay


def instant_provider(client, **kwargs):
    fake = FakeTime()
    provider = AniDBProvider(client, client_name="anime_picker_test", client_version=3,
                             min_interval=2.0, clock=fake.clock, sleeper=fake.sleep, **kwargs)
    return provider, fake


def candidate(mal="777"):
    ids = (ExternalId("anilist", "21"),) + ((ExternalId("mal", mal),) if mal else ())
    return AniListCandidate(21, ids, AniListTitle(romaji="Fixture Anime"))


def test_parse_anime_and_episode_types_without_inventing_absolute_numbers():
    anime = parse_anime_xml(XML)
    assert anime.anidb_id == 12345
    assert anime.anime_type == "TV"
    assert anime.episode_count == 3
    assert [e.episode_type for e in anime.episodes] == [EpisodeType.TV, EpisodeType.TV, EpisodeType.SPECIAL]
    assert [e.anidb_episode_id for e in anime.episodes] == [90001, 90002, 90003]
    assert anime.episodes[0].air_date.isoformat() == "2021-01-10"
    assert all(e.absolute_number is None for e in anime.episodes)
    assert anime.related_anime[0].relation_type == "sequel"


def test_mapping_requires_exact_mal_resource_not_title_similarity():
    mapping = map_from_anidb_xml(candidate(), XML)
    assert mapping.anidb_id == 12345
    assert mapping.anilist_id == 21
    assert mapping.matched_namespace == "mal"
    assert "exact identifier" in mapping.evidence
    assert map_from_anidb_xml(candidate("778"), XML) is None
    assert map_from_anidb_xml(candidate(None), XML) is None


@pytest.mark.parametrize(("api_type", "expected"), [
    ("Movie", "MOVIE"), ("OVA", "OVA"), ("Web", "ONA"),
    ("TV Series", "TV"), ("Unknown future type", "OTHER"),
])
def test_anime_kind_mapping(api_type, expected):
    payload = XML.replace(b"TV Series", api_type.encode())
    assert parse_anime_xml(payload).anime_type == expected


def test_parser_rejects_duplicate_episode_ids_and_dtd():
    duplicate = XML.replace(b"</episodes>", b'<episode id="90001"><epno type="1">3</epno></episode></episodes>')
    with pytest.raises(ValueError, match="Duplicate"):
        parse_anime_xml(duplicate)
    with pytest.raises(ValueError, match="DTD"):
        parse_anime_xml(b'<!DOCTYPE x [<!ENTITY y "z">]><anime id="1"/>')


@pytest.mark.asyncio
async def test_provider_sends_registered_client_and_caches_response():
    calls = []
    def handler(request):
        calls.append(request)
        assert request.url.params["request"] == "anime"
        assert request.url.params["client"] == "anime_picker_test"
        assert request.url.params["clientver"] == "3"
        assert request.url.params["protover"] == "1"
        assert request.url.params["aid"] == "12345"
        return httpx.Response(200, content=XML)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider, _ = instant_provider(client)
    first = await provider.get_anime(12345)
    second = await provider.get_anime(12345)
    assert first.status == ProviderStatus.OK and first.anime.episodes
    assert second.status == ProviderStatus.OK and second.cache_hit
    assert len(calls) == 1
    await client.aclose()


@pytest.mark.asyncio
async def test_provider_maps_rate_limit_and_retry_after():
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(429, headers={"Retry-After": "45"})
    ))
    provider, _ = instant_provider(client)
    result = await provider.get_anime(12345)
    assert result.status == ProviderStatus.RATE_LIMITED
    assert result.retry_after_seconds == 45
    await client.aclose()


@pytest.mark.asyncio
async def test_provider_handles_api_error_document_and_invalid_xml():
    responses = iter([b"<error>aid Missing or Invalid</error>", b"<anime"])
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=next(responses))
    ))
    provider, _ = instant_provider(client)
    error = await provider.get_anime(1)
    malformed = await provider.get_anime(2)
    assert error.status == ProviderStatus.ERROR
    assert "aid Missing" in error.error
    assert malformed.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
async def test_provider_rejects_response_id_mismatch():
    payload = XML.replace(b'id="12345"', b'id="12346"', 1)
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=payload)))
    provider, _ = instant_provider(client)
    result = await provider.get_anime(12345)
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


def test_client_name_is_mandatory_and_real_rate_floor_is_enforced():
    with pytest.raises(ValueError, match="registered client_name"):
        AniDBProvider(client_name=" ")
    with pytest.raises(ValueError, match="2 seconds"):
        AniDBProvider(client_name="test", min_interval=1.0)


@pytest.mark.asyncio
async def test_provider_singleflight_coalesces_concurrent_identical_requests():
    calls = 0
    async def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(200, content=XML)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider, _ = instant_provider(client)
    first, second = await __import__("asyncio").gather(
        provider.get_anime(12345), provider.get_anime(12345)
    )
    assert first.status == second.status == ProviderStatus.OK
    assert calls == 1
    await client.aclose()


@pytest.mark.asyncio
async def test_provider_enforces_two_second_gap_between_distinct_http_requests():
    requests = []
    def handler(request):
        requests.append(request)
        body = XML.replace(b'id="12345"', f'id="{request.url.params["aid"]}"'.encode(), 1)
        return httpx.Response(200, content=body)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider, fake_time = instant_provider(client)
    await provider.get_anime(12345)
    await provider.get_anime(12346)
    assert len(requests) == 2
    assert fake_time.sleeps == [2.0]
    await client.aclose()


@pytest.mark.asyncio
async def test_provider_returns_candidate_mapping_only_for_exact_mal_resource():
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=XML)
    ))
    provider, _ = instant_provider(client)
    matched = await provider.get_anime_for_candidate(candidate(), 12345)
    mismatched = await provider.get_anime_for_candidate(candidate("778"), 12345)
    assert matched.status == ProviderStatus.OK
    assert matched.mapping is not None
    assert (matched.mapping.anilist_id, matched.mapping.anidb_id, matched.mapping.matched_value) == (21, 12345, "777")
    assert mismatched.status == ProviderStatus.OK
    assert mismatched.mapping is None
    assert "exact MAL" in mismatched.warnings[0]
    await client.aclose()
