import asyncio
import httpx
from anime_picker.domain import ProviderStatus
from anime_picker.providers.animetosho import AnimeToshoProvider, AnimeToshoLegacyProvider


def test_animetosho_v1_uses_exact_anidb_series_id_and_fetches_batch_manifest():
    async def run():
        requests = []
        def handler(request):
            requests.append(request)
            if request.url.path == "/json/v1/series/anidb/303":
                return httpx.Response(200, json={"ok": True, "data": {"releases": [
                    {"id": 77, "title": "[Group] Example Season 1 Batch",
                     "info_hash": "AABBCCDDEEFF00112233445566778899AABBCCDD",
                     "magnet": "magnet:?xt=urn:btih:aabbccddeeff00112233445566778899aabbccdd",
                     "torrent_url": "https://storage.animetosho.net/torrent/77.torrent",
                     "size_bytes": 5000, "seeders": 12, "leechers": 2,
                     "file_count": 2, "is_batch": True,
                     "series": {"anidb_aid": 303, "anidb_eid": None, "episode_number": None}}
                ]}})
            if request.url.path == "/json" and request.url.params.get("show") == "torrent":
                assert request.url.params.get("btih") == "aabbccddeeff00112233445566778899aabbccdd"
                return httpx.Response(200, json={"id": 77, "files": [
                    {"filename": "Example S01E01.mkv", "size_bytes": 2500},
                    {"filename": "Example S01E02.mkv", "size_bytes": 2500}
                ]})
            raise AssertionError(request.url)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await AnimeToshoProvider(client=client).search("Example", anidb_aid=303)
            assert result.status == ProviderStatus.OK
            assert len(result.items) == 1
            release = result.items[0]
            assert release.external_ids["raw_anidb_aid"] == 303
            assert release.info_hash == "aabbccddeeff00112233445566778899aabbccdd"
            assert [f.path for f in release.files] == ["Example S01E01.mkv", "Example S01E02.mkv"]
            assert [f.size_bytes for f in release.files] == [2500, 2500]
            assert requests[0].url.path == "/json/v1/series/anidb/303"
    asyncio.run(run())


def test_animetosho_v1_title_fallback_remains_unverified():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request:
            httpx.Response(200, json={"ok": True, "data": [
                {"id": 9, "title": "Example S01E01", "series": {"anidb_aid": 303,
                 "anidb_eid": 404, "episode_number": 1}, "size_bytes": 1000}
            ]})
        )) as client:
            result = await AnimeToshoProvider(client=client).search("Example")
            assert result.status == ProviderStatus.PARTIAL
            assert "unverified" in " ".join(result.warnings).lower()
    asyncio.run(run())


def test_animetosho_v1_missing_series_endpoint_is_disabled():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(410)
        )) as client:
            result = await AnimeToshoProvider(client=client).search("Example", anidb_aid=303)
            assert result.status == ProviderStatus.DISABLED
    asyncio.run(run())


def test_legacy_animetosho_searches_archived_feed_when_available():
    async def run():
        def handler(request):
            assert request.url.host == "feed.animetosho.org"
            assert request.url.path == "/json"
            return httpx.Response(200, json=[{
                "title": "Example S01E01", "total_size": 1000, "seeders": 3,
                "magnet_uri": "magnet:?xt=urn:btih:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
            }])
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await AnimeToshoLegacyProvider(client=client).search("Example")
        assert result.status == ProviderStatus.OK
        assert result.provider == "animetosho"
        assert result.items[0].size_bytes == 1000
    asyncio.run(run())


def test_animetosho_fetches_manifest_for_season_pack_without_batch_flag():
    async def run():
        requests = []

        def handler(request):
            requests.append(request)
            if request.url.path == "/json/v1/series/anidb/18886":
                return httpx.Response(200, json={"ok": True, "data": {"releases": [{
                    "id": 631504,
                    "title": "[Salieri] Frieren - Beyond Journey's End S2 - BD1080p",
                    "size_bytes": 31500000000,
                    "file_count": 10,
                    "series": {"anidb_aid": 18886, "anidb_eid": None, "episode_number": None},
                }]}})
            if request.url.path == "/json" and request.url.params.get("show") == "torrent":
                return httpx.Response(200, json={"id": 631504, "files": [
                    {"filename": f"Frieren S02E{episode:02d}.mkv", "size_bytes": 3000000000}
                    for episode in range(1, 11)
                ]})
            raise AssertionError(request.url)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await AnimeToshoProvider(client=client).search(
                "", anidb_aid=18886
            )

        assert result.status == ProviderStatus.OK
        release = result.items[0]
        assert release.season_number == 2
        assert release.is_batch is True
        assert len(release.files) == 10
        assert release.external_ids["detail_enriched"] is True
        assert release.external_ids["batch_classification_evidence"] == "multi_video_file_manifest"
        assert requests[1].url.params.get("id") == "631504"

    asyncio.run(run())

def test_animetosho_keeps_source_page_separate_from_torrent_download():
    release = AnimeToshoProvider._release({
        "id": 77,
        "title": "[Group] Example S01E01",
        "size_bytes": 5000,
        "torrent_url": "https://storage.animetosho.net/torrent/77.torrent",
        "url": "https://animetosho.net/view/77",
        "series": {"anidb_aid": 303, "anidb_eid": 404, "episode_number": 1},
    })

    assert release is not None
    assert release.page_url == "https://animetosho.net/view/77"
    assert release.source_urls == ["https://animetosho.net/view/77"]
    assert release.torrent_file_url == "https://storage.animetosho.net/torrent/77.torrent"

