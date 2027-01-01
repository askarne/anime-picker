import httpx
import pytest
from anime_picker.domain import ProviderStatus
from anime_picker.providers.anirena import AniRenaProvider


@pytest.mark.asyncio
async def test_anirena_requires_api_key():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: pytest.fail("unexpected request"))) as client:
        result = await AniRenaProvider(client=client).search("Frieren")
    assert result.status == ProviderStatus.AUTH_REQUIRED


@pytest.mark.asyncio
async def test_anirena_exchanges_api_key_then_uses_documented_search_contract():
    seen = []
    def handler(req):
        seen.append((req.method, req.url.path, req.headers.get("Authorization"), req.content))
        if req.url.path.endswith("/auth/token"):
            assert req.method == "POST"
            assert req.headers["Authorization"] == "ApiKey permanent-key"
            return httpx.Response(200, json={"token": "short-lived-token", "expires_in": 3600})
        if req.method == "GET":
            assert req.url.path.endswith("/torrent/x")
            assert req.headers["Authorization"] == "Bearer short-lived-token"
            return httpx.Response(200, json={"id": "x", "title": "Example", "size_bytes": 1234, "files": []})
        assert req.method == "POST"
        assert req.headers["Authorization"] == "Bearer short-lived-token"
        assert req.url.path.endswith("/torrents/search")
        assert b'"q":"Frieren"' in req.content
        assert b'"category":"anime"' in req.content
        return httpx.Response(200, json={"torrents": [
            {"id": "x", "title": "Example", "magnet": "magnet:?xt=test", "size_bytes": 1234}
        ]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await AniRenaProvider(client=client, api_key="permanent-key").search("Frieren")
    assert result.status == ProviderStatus.OK
    assert result.items[0].anime_identity is None
    assert result.items[0].size_bytes == 1234
    assert [item[1].rsplit("/", 1)[-1] for item in seen] == ["token", "search", "x"]

@pytest.mark.asyncio
async def test_anirena_uses_release_page_and_keeps_torrent_download_separate():
    torrent_id = "01a2471b-75e9-7405-b25f-a972625333f2"

    def handler(req):
        if req.url.path.endswith("/auth/token"):
            return httpx.Response(200, json={"token": "token", "expires_in": 3600})
        if req.url.path.endswith("/torrents/search"):
            return httpx.Response(200, json={"torrents": [{
                "id": torrent_id,
                "title": "Example S01E01 WEB-DL",
                "size_bytes": 1234,
                "torrent_url": f"https://www.anirena.com/torrents/{torrent_id}.torrent",
                "magnet": "magnet:?xt=urn:btih:" + "a" * 40,
            }]})
        if req.url.path.endswith("/torrent/" + torrent_id):
            return httpx.Response(200, json={
                "id": torrent_id,
                "title": "Example S01E01 WEB-DL",
                "size_bytes": 1234,
                "files": [],
            })
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await AniRenaProvider(client=client, api_key="key").search("Example")

    release = result.items[0]
    assert release.page_url == f"https://www.anirena.com/torrent/{torrent_id}"
    assert release.torrent_file_url == f"https://www.anirena.com/torrents/{torrent_id}.torrent"
    assert release.page_url != release.torrent_file_url

