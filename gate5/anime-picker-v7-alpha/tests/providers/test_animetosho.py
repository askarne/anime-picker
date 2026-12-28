import httpx
import pytest
from anime_picker.domain import ProviderStatus
from anime_picker.providers.animetosho import AnimeToshoProvider

@pytest.mark.asyncio
async def test_archive_candidates_are_not_identity_proof():
    def handler(req):
        assert req.url.params["q"] == "Frieren"
        return httpx.Response(200, json=[{"title": "Frieren", "total_size": 1234, "seeders": 4}])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await AnimeToshoProvider(client=client).search("Frieren")
    assert result.status == ProviderStatus.PARTIAL
    assert result.items[0].size_bytes == 1234
    assert result.items[0].anime_identity is None

@pytest.mark.asyncio
async def test_archive_unavailable_not_empty():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as client:
        result = await AnimeToshoProvider(client=client).search("Frieren")
    assert result.status == ProviderStatus.UNAVAILABLE
