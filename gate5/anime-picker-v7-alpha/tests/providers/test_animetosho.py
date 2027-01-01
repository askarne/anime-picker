import httpx
import pytest
from anime_picker.domain import ProviderStatus
from anime_picker.providers.animetosho import AnimeToshoLegacyProvider


@pytest.mark.asyncio
async def test_legacy_archive_search_uses_original_json_feed():
    def handler(req):
        assert req.url.host == "feed.animetosho.org"
        assert req.url.path == "/json"
        assert req.url.params["q"] == "Frieren"
        return httpx.Response(200, json=[{
            "title": "Frieren", "total_size": 1234, "seeders": 4,
            "magnet_uri": "magnet:?xt=urn:btih:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            "link": "https://animetosho.org/view/123",
        }])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await AnimeToshoLegacyProvider(client=client).search("Frieren")
    assert result.status == ProviderStatus.OK
    assert result.items[0].size_bytes == 1234
    assert result.items[0].anime_identity is None
    assert result.items[0].provider == "animetosho"


@pytest.mark.asyncio
async def test_legacy_archive_unavailable_is_reported_not_as_empty():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as client:
        result = await AnimeToshoLegacyProvider(client=client).search("Frieren")
    assert result.status == ProviderStatus.UNAVAILABLE


@pytest.mark.asyncio
async def test_legacy_archive_404_is_disabled_but_provider_is_retained():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(404))) as client:
        result = await AnimeToshoLegacyProvider(client=client).search("Frieren")
    assert result.status == ProviderStatus.DISABLED
    assert "archive" in result.error.lower()
