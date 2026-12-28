import asyncio
import httpx
from anime_picker.domain import ProviderStatus
from anime_picker.providers.animap import AniMapProvider
from anime_picker.providers.tokyotosho import TokyoToshoProvider
from anime_picker.providers.tokyoinsider import TokyoInsiderProvider
from anime_picker.providers.animetosho import AnimeToshoProvider


def test_animap_exact_anilist_crosswalk_and_anisearch_record():
    async def run():
        def handler(request):
            if request.url.path == "/api/v1/map/anilist/101":
                return httpx.Response(200, json={"sources": [
                    "https://anilist.co/anime/101", "https://myanimelist.net/anime/202",
                    "https://anidb.net/anime/303", "https://www.anisearch.com/anime/404,example"]})
            if request.url.path == "/api/anisearch/404":
                return httpx.Response(200, json={"id": 404,
                    "external_ids": {"myanimelist": 202, "anidb": 303}, "title": "Example"})
            raise AssertionError(request.url)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await AniMapProvider(client=client).anisearch(
                101, expected_mal_id=202, expected_anidb_id=303)
            assert result.status == ProviderStatus.OK
            assert result.anisearch_id == 404
            assert result.record["title"] == "Example"
    asyncio.run(run())


def test_animap_rejects_conflicting_or_mismatched_identity():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request:
            httpx.Response(200, json={"sources": [
                "https://anilist.co/anime/101", "https://myanimelist.net/anime/999",
                "https://www.anisearch.com/anime/404"]})
        )) as client:
            result = await AniMapProvider(client=client).anisearch(101, expected_mal_id=202)
            assert result.status == ProviderStatus.PARTIAL
    asyncio.run(run())


def test_tokyotosho_rss_fallback_parser():
    body = """<?xml version="1.0"?><rss><channel><item><title>Example S01E01</title>
    <link>https://www.tokyotosho.info/details.php?id=7</link></item></channel></rss>"""
    rows = TokyoToshoProvider._parse(body, "https://www.tokyotosho.info/rss.php", 10)
    assert len(rows) == 1
    assert rows[0].title == "Example S01E01"
    assert rows[0].provider == "tokyotosho"


def test_tokyotosho_marks_unreachable_as_unavailable():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(503)
        )) as client:
            result = await TokyoToshoProvider(client=client).search("Example")
            assert result.status == ProviderStatus.DISABLED
            assert "routes" in " ".join(result.warnings)
    asyncio.run(run())


def test_tokyoinsider_does_not_bypass_cloudflare():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(403)
        )) as client:
            result = await TokyoInsiderProvider(client=client).search("Example")
            assert result.status == ProviderStatus.DISABLED
    asyncio.run(run())


def test_animetosho_successor_endpoint_unavailable_is_explicit():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(410)
        )) as client:
            result = await AnimeToshoProvider(client=client).search("Example")
            assert result.status == ProviderStatus.DISABLED
    asyncio.run(run())


def test_animap_uses_fribb_crosswalk_when_ani_search_id_missing():
    async def run():
        def handler(request):
            if request.url.path == "/api/v1/map/anilist/101":
                return httpx.Response(200, json={"sources": [
                    "https://anilist.co/anime/101", "https://myanimelist.net/anime/202",
                    "https://anidb.net/anime/303"]})
            if request.url.path == "/api/v1/map/mal/202":
                return httpx.Response(404)
            if request.url.host == "raw.githubusercontent.com":
                return httpx.Response(200, json=[{"anilist_id": 101, "anisearch_id": 404,
                    "mal_id": 202, "anidb_id": 303}])
            if request.url.path == "/api/anisearch/404":
                return httpx.Response(200, json={"id": 404,
                    "external_ids": {"myanimelist": 202, "anidb": 303}})
            raise AssertionError(request.url)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await AniMapProvider(client=client).anisearch(
                101, expected_mal_id=202, expected_anidb_id=303)
            assert result.status == ProviderStatus.OK
            assert result.anisearch_id == 404
    asyncio.run(run())


def test_tokyotosho_details_enrich_size_hash_seeders_and_magnet():
    async def run():
        info_hash = "aabbccddeeff00112233445566778899aabbccdd"
        def handler(request):
            if request.url.path == "/":
                return httpx.Response(404)
            if request.url.path == "/rss.php":
                return httpx.Response(404)
            if request.url.path == "/search.php":
                return httpx.Response(200, headers={"content-type": "text/html"},
                    text='<a href="/details.php?id=7">Details</a>')
            if request.url.path == "/details.php":
                return httpx.Response(200, headers={"content-type": "text/html"},
                    text=f'<div>Torrent Name: [Group] Example S01E01 1080p Filesize: 1.5 GiB BT Info Hash: {info_hash} Seeders: 8 Leechers: 2</div><a href="magnet:?xt=urn:btih:{info_hash}">Magnet</a>')
            raise AssertionError(request.url)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await TokyoToshoProvider(client=client).search("Example")
            assert result.status == ProviderStatus.PARTIAL
            release = result.items[0]
            assert release.title == "[Group] Example S01E01 1080p"
            assert release.size_bytes == int(1.5 * 1024**3)
            assert release.info_hash == info_hash
            assert release.seeders == 8
            assert release.leechers == 2
            assert release.magnet.startswith("magnet:")
    asyncio.run(run())


def test_animap_uses_mal_route_when_anilist_route_is_missing():
    async def run():
        def handler(request):
            if request.url.path == "/api/v1/map/anilist/101":
                return httpx.Response(404)
            if request.url.path == "/api/v1/map/mal/202":
                return httpx.Response(200, json={"sources": [
                    "https://anilist.co/anime/101", "https://myanimelist.net/anime/202",
                    "https://anidb.net/anime/303", "https://anisearch.com/anime/404,example"]})
            if request.url.path == "/api/anisearch/404":
                return httpx.Response(200, json={"id": 404,
                    "external_ids": {"myanimelist": 202, "anidb": 303}})
            raise AssertionError(request.url)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await AniMapProvider(client=client).anisearch(
                101, expected_mal_id=202, expected_anidb_id=303)
            assert result.status == ProviderStatus.OK
            assert result.anisearch_id == 404
    asyncio.run(run())
