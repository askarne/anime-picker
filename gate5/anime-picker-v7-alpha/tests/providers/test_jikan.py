import httpx
import pytest
from anime_picker.domain import ProviderStatus
from anime_picker.providers.jikan import JikanProvider

@pytest.mark.asyncio
async def test_jikan_pagination():
    def handler(request):
        assert request.url.path == "/v4/anime/123/episodes"
        page = int(request.url.params["page"])
        return httpx.Response(200, json={"data": [{"mal_id": page, "title": "Episode"}],
                                         "pagination": {"has_next_page": page == 1}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await JikanProvider(client=client, base_url='https://api.jikan.moe/v4').episodes(123)
    assert result.status == ProviderStatus.OK
    assert [x["mal_id"] for x in result.episodes] == [1, 2]

@pytest.mark.asyncio
async def test_jikan_duplicate_and_rate_limit():
    def handler(request):
        if request.url.params["page"] == "1":
            return httpx.Response(200, json={"data": [{"mal_id": 1}], "pagination": {"has_next_page": True}})
        return httpx.Response(429, headers={"Retry-After": "60"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await JikanProvider(client=client, base_url='https://api.jikan.moe/v4').episodes(123)
    assert result.status == ProviderStatus.PARTIAL
    assert result.retry_after_seconds == 60
    assert len(result.episodes) == 1

@pytest.mark.asyncio
async def test_jikan_invalid_schema():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"data": []}))) as client:
        result = await JikanProvider(client=client, base_url='https://api.jikan.moe/v4').episodes(123)
    assert result.status == ProviderStatus.INVALID_SCHEMA
