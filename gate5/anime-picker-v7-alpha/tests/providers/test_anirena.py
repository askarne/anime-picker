import httpx
import pytest
from anime_picker.domain import ProviderStatus
from anime_picker.providers.anirena import AniRenaProvider

@pytest.mark.asyncio
async def test_anirena_requires_token():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: pytest.fail("unexpected request"))) as client:
        result = await AniRenaProvider(client=client).search("Frieren")
    assert result.status == ProviderStatus.AUTH_REQUIRED

@pytest.mark.asyncio
async def test_anirena_search_is_unverified():
    def handler(req):
        assert req.method == "POST"
        assert req.headers["Authorization"] == "Bearer test"
        return httpx.Response(200, json={"torrents": [{"id": "x", "title": "Example", "magnet": "magnet:?xt=test"}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await AniRenaProvider(client=client).search("Example", token="test")
    assert result.status == ProviderStatus.OK
    assert result.items[0].anime_identity is None
    assert result.items[0].size_bytes == 0
