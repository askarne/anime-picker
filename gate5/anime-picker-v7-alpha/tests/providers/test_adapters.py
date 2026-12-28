import json
import httpx
import pytest
from anime_picker.domain import ProviderStatus, ReleaseKind
from anime_picker.providers import TsukiHimeProvider, NekoBTProvider

@pytest.mark.asyncio
async def test_tsukihime_normalizes_results_and_paginates_params():
    seen = {}
    def handler(request):
        seen.update(dict(request.url.params))
        return httpx.Response(200, json={"results": [{"id": 12, "title": "[Group] Show S02E03 WEB-DL", "totalsize": 1234, "seeders": 9, "btih": "a"*40}]})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = TsukiHimeProvider(client)
    result = await provider.search("Show", limit=500, offset=20)
    assert result.status == ProviderStatus.OK
    assert len(result.items) == 1
    item = result.items[0]
    assert item.season_number == 2 and item.episodes == [3]
    assert item.release_kind == ReleaseKind.WEB
    assert item.size_bytes == 1234 and item.seeders == 9
    assert item.magnet.startswith("magnet:?xt=urn:btih:")
    assert seen["limit"] == "100" and seen["offset"] == "20"
    await client.aclose()

@pytest.mark.asyncio
async def test_nekobt_search_is_public_and_uses_sort_by():
    seen = {}
    def handler(request):
        seen["params"] = dict(request.url.params)
        seen["cookie"] = request.headers.get("cookie")
        return httpx.Response(200, json={"data": {"results": [{"id": "77", "title": "Show Season 2 Episode 03 WEB-DL", "size_bytes": 5000, "media_episode_ids": [9001]}]}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = NekoBTProvider(client)
    result = await provider.search("Show", sort_by="seeders")
    assert result.status == ProviderStatus.OK
    assert seen["params"]["sort_by"] == "seeders"
    assert "sort" not in seen["params"]
    assert seen["cookie"] is None
    assert result.items[0].episodes == [3]
    assert result.items[0].external_ids["raw_episode_ids"] == [9001]
    await client.aclose()

@pytest.mark.asyncio
async def test_nekobt_rate_limit_preserves_retry_after():
    def handler(request): return httpx.Response(429, headers={"Retry-After": "17"})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await NekoBTProvider(client).search("Show")
    assert result.status == ProviderStatus.RATE_LIMITED
    assert result.retry_after_seconds == 17
    await client.aclose()

@pytest.mark.asyncio
async def test_provider_rejects_unknown_payload_shape():
    def handler(request): return httpx.Response(200, json={"unexpected": {"records": []}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Show")
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()

@pytest.mark.asyncio
async def test_sha256_hash_is_not_misrepresented_as_btih():
    def handler(request):
        return httpx.Response(200, json={"results": [{"title": "Show WEB-DL", "infohash": "b"*64}]})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Show")
    # SHA-256 is not a BitTorrent v1 BTIH and must not enter the BTIH field.
    assert result.items[0].info_hash == ""
    assert result.items[0].magnet == ""
    await client.aclose()
