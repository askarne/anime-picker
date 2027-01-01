import httpx
import pytest

from anime_picker.domain import ProviderStatus
from anime_picker.providers.tokyotosho import TokyoToshoProvider


def test_tokyotosho_query_filter_requires_all_query_tokens():
    matches = TokyoToshoProvider._matches_query
    assert matches("[Group] Frieren Beyond Journey's End S02E01", "Frieren")
    assert matches("[Group] Frieren Beyond Journey's End S02E01", "Frieren Journey")
    assert not matches("Frieren doujin illustration.zip", "Frieren season 2")


@pytest.mark.asyncio
async def test_tokyotosho_uses_anime_category_and_returns_enriched_release_only():
    info_hash = "a" * 40

    def handler(request):
        if request.url.path == "/" and request.url.params.get("cat") == "1":
            assert "terms" not in request.url.params
            return httpx.Response(200, text="""
                <a href="/details.php?id=123">[Group] Frieren S02E01 WEB-DL</a>
                <a href="/details.php?id=456">Frieren artbook</a>
            """, headers={"content-type": "text/html"})
        if request.url.path == "/details.php" and request.url.params["id"] == "123":
            return httpx.Response(200, text=f"""
                <html><body>
                Torrent Name: [Group] Frieren S02E01 WEB-DL
                Date Submitted: today
                Filesize: 10 MB
                BT Info Hash: {info_hash}
                Seeders: 5
                Leechers: 1
                <a href="magnet:?xt=urn:btih:{info_hash}">Magnet</a>
                </body></html>
            """, headers={"content-type": "text/html"})
        if request.url.path == "/details.php" and request.url.params["id"] == "456":
            return httpx.Response(200, text="""
                <html><body>
                Torrent Name: Frieren artbook
                Date Submitted: today
                Filesize: 2 MB
                </body></html>
            """, headers={"content-type": "text/html"})
        return httpx.Response(404)

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        follow_redirects=False,
    ) as client:
        result = await TokyoToshoProvider(client=client).search("Frieren", limit=10)

    assert result.status == ProviderStatus.PARTIAL
    assert len(result.items) == 1
    release = result.items[0]
    assert release.title == "[Group] Frieren S02E01 WEB-DL"
    assert release.size_bytes == 10_000_000
    assert release.page_url == "https://www.tokyotosho.info/details.php?id=123"
    assert release.info_hash == info_hash
    assert release.magnet.endswith(info_hash)
