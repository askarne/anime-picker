import httpx
import pytest

from anime_picker.domain import ProviderStatus
from anime_picker.providers import AniListProvider


def media_row(**overrides):
    row = {
        "id": 21,
        "idMal": 101,
        "title": {"romaji": "Example", "english": "Example Show", "native": "例", "userPreferred": "Example Show"},
        "synonyms": ["Alias"],
        "format": "TV",
        "status": "FINISHED",
        "seasonYear": 2020,
        "episodes": 12,
        "countryOfOrigin": "JP",
        "relations": {"edges": [{"relationType": "SEQUEL", "node": {
            "id": 22, "type": "ANIME", "format": "TV",
            "title": {"romaji": "Next", "english": "Next", "native": "次", "userPreferred": "Next"}
        }}]},
    }
    row.update(overrides)
    return row


@pytest.mark.asyncio
async def test_anilist_posts_graphql_variables_and_returns_multiple_candidates():
    seen = {}
    def handler(request):
        seen["method"] = request.method
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"data": {"Page": {"media": [media_row(), media_row(id=23, idMal=None)]}}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await AniListProvider(client).search("Example", per_page=100)
    assert result.status == ProviderStatus.OK
    assert len(result.candidates) == 2
    assert seen["method"] == "POST"
    assert '"search":"Example"' in seen["body"]
    assert '"perPage":25' in seen["body"]
    assert result.candidates[0].external_ids[0].namespace == "anilist"
    assert result.candidates[0].external_ids[1].namespace == "mal"
    assert result.candidates[0].relations[0].relation_type == "SEQUEL"
    await client.aclose()


@pytest.mark.asyncio
async def test_anilist_rate_limit_preserves_retry_after():
    def handler(request): return httpx.Response(429, headers={"Retry-After": "31"})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await AniListProvider(client).search("Example")
    assert result.status == ProviderStatus.RATE_LIMITED
    assert result.retry_after_seconds == 31
    await client.aclose()


@pytest.mark.asyncio
async def test_anilist_rejects_malformed_graphql_shape():
    def handler(request): return httpx.Response(200, json={"unexpected": {}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await AniListProvider(client).search("Example")
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
async def test_anilist_rejects_malformed_candidate_instead_of_silently_dropping():
    def handler(request): return httpx.Response(200, json={"data": {"Page": {"media": [{"id": 4}]}}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await AniListProvider(client).search("Example")
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
async def test_anilist_empty_query_does_not_make_request():
    def handler(request): raise AssertionError("network must not be called")
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await AniListProvider(client).search("   ")
    assert result.status == ProviderStatus.ERROR
    await client.aclose()


@pytest.mark.asyncio
async def test_anilist_graphql_partial_data_is_marked_partial():
    def handler(request):
        return httpx.Response(200, json={"errors": [{"message": "partial"}], "data": {"Page": {"media": [media_row()]}}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await AniListProvider(client).search("Example")
    assert result.status == ProviderStatus.PARTIAL
    assert len(result.candidates) == 1
    assert result.warnings
    await client.aclose()
