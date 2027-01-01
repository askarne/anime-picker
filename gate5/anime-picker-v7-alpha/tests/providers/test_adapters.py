import json
import httpx
import pytest
from anime_picker.domain import ProviderStatus, ReleaseKind
from anime_picker.ranking import build_ranked_report
from anime_picker.providers import TsukiHimeProvider, NekoBTProvider

@pytest.mark.asyncio
async def test_nekobt_resolves_media_id_from_exact_anilist_identity():
    seen = {}
    def handler(request):
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json={"error": False, "data": {
            "media_id": "s462", "anilist_id": 182255
        }})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    resolved = await NekoBTProvider(client).resolve_media_id(182255)
    assert resolved == "s462"
    assert seen["path"] == "/api/v1/media/resolve"
    assert seen["params"] == {"id": "anilist-182255"}
    await client.aclose()


@pytest.mark.asyncio
async def test_nekobt_rejects_mismatched_anilist_resolution():
    def handler(request):
        return httpx.Response(200, json={"error": False, "data": {
            "media_id": "s999", "anilist_id": 999
        }})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    assert await NekoBTProvider(client).resolve_media_id(182255) is None
    await client.aclose()


@pytest.mark.asyncio
async def test_tsukihime_resolves_numeric_id_from_exact_anilist_identity():
    seen = {}
    def handler(request):
        seen["path"] = request.url.path
        return httpx.Response(200, json={"id": 284, "anilist": 182255})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    resolved = await TsukiHimeProvider(client).resolve_anime_id(182255)
    assert resolved == "284"
    assert seen["path"] == "/v1/animes/anilist/182255"
    await client.aclose()


@pytest.mark.asyncio
async def test_tsukihime_rejects_mismatched_anilist_resolution():
    def handler(request):
        return httpx.Response(200, json={"id": 999, "anilist": 999})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    assert await TsukiHimeProvider(client).resolve_anime_id(182255) is None
    await client.aclose()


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
async def test_nekobt_keeps_title_query_with_exact_media_id_scope():
    seen = {}
    def handler(request):
        seen.update(dict(request.url.params))
        return httpx.Response(200, json={"data": {"results": []}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await NekoBTProvider(client).search("Marumaru", media_id="s189513")
    assert result.status == ProviderStatus.EMPTY
    assert seen["query"] == "Marumaru"
    assert seen["media_id"] == "s189513"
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


@pytest.mark.asyncio
async def test_nekobt_fetches_detail_file_manifest_for_batch():
    calls = []
    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/torrents/search"):
            return httpx.Response(200, json={"data": {"results": [{"id": "77", "title": "Example Batch 01-02 WEB-DL", "filesize": "9000", "batch": True}]}})
        return httpx.Response(200, json={"error": False, "data": {"id": "77", "title": "Example Batch 01-02 WEB-DL", "filesize": "9000", "batch": True, "anilist_id": 182255, "anilist_ids": [182255], "media_id": "s462", "media_episode_ids": ["12020"], "files": [{"path": "Example.S01E01.mkv", "length": 4000, "offset": 0}]}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await NekoBTProvider(client).search("Example")
    assert result.status == ProviderStatus.OK
    assert calls == ["/api/v1/torrents/search", "/api/v1/torrents/77"]
    assert result.items[0].external_ids["detail_enriched"] is True
    assert result.items[0].external_ids["raw"]["anilist_id"] == 182255
    assert result.items[0].external_ids["raw"]["anilist_ids"] == [182255]
    assert result.items[0].external_ids["raw_media_id"] == "s462"
    assert result.items[0].files[0].size_bytes == 4000
    assert result.items[0].files[0].offset_bytes == 0
    assert result.items[0].files[0].confidence == 0.0
    await client.aclose()


@pytest.mark.asyncio
async def test_tsukihime_fetches_detail_file_manifest_for_batch():
    calls = []
    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/search/torrents"):
            return httpx.Response(200, json={"results": [{"id": 12, "title": "Example Batch 01-02 WEB-DL", "totalsize": 9000}]})
        # Match the user-supplied TsukiHime detail response shape:
        # a single torrent object under data, not a search results array.
        return httpx.Response(200, json={"error": False, "data": {"id": 12, "title": "Example Batch 01-02 WEB-DL", "totalsize": 9000, "filecount": 2, "files": [{"path": "Example.S01E01.mkv", "length": 4000}]}})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Example")
    assert result.status == ProviderStatus.OK
    assert calls == ["/v1/search/torrents", "/v1/torrents/12"]
    assert result.items[0].external_ids["detail_enriched"] is True
    assert result.items[0].files[0].size_bytes == 4000
    assert result.items[0].files[0].confidence == 0.0
    assert result.items[0].external_ids["manifest_declared_file_count"] == 2
    await client.aclose()


@pytest.mark.asyncio
async def test_tsukihime_accepts_root_detail_object_with_files():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/search/torrents"):
            return httpx.Response(200, json={"results": [{
                "id": 26487,
                "title": "[Group] Example S01 Batch Blu-ray",
                "totalsize": 9000,
            }]})
        # Current live detail variant: the torrent object is the JSON root.
        return httpx.Response(200, json={
            "id": 26487,
            "title": "[Group] Example S01 Batch Blu-ray",
            "totalsize": 9000,
            "filecount": 1,
            "files": [{"filename": "Example.S01E01.mkv", "size": 9000}],
        })

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Example")

    assert result.status == ProviderStatus.OK
    assert calls == ["/v1/search/torrents", "/v1/torrents/26487"]
    assert result.items[0].external_ids["detail_enriched"] is True
    assert result.items[0].external_ids["manifest_declared_file_count"] == 1
    assert result.items[0].files[0].path == "Example.S01E01.mkv"
    assert result.items[0].files[0].size_bytes == 9000
    await client.aclose()


@pytest.mark.asyncio
async def test_tsukihime_partial_detail_manifest_is_rejected_by_full_ranking_pipeline():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/search/torrents"):
            return httpx.Response(200, json={
                "results": [{
                    "id": 26487,
                    "title": "[Group] Example S01 Batch Blu-ray",
                    "totalsize": 9000,
                }]
            })
        # Simulate a partial detail response: provider declares two files,
        # but returns one file whose byte length alone equals the release
        # aggregate. Count integrity must catch this independently.
        return httpx.Response(200, json={
            "error": False,
            "data": {
                "id": 26487,
                "title": "[Group] Example S01 Batch Blu-ray",
                "totalsize": 9000,
                "filecount": 2,
                "files": [{
                    "path": "Example.S01E01.mkv",
                    "length": 9000,
                }],
            },
        })

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = TsukiHimeProvider(client)
    result = await provider.search("Example")

    assert result.status == ProviderStatus.OK
    assert calls == ["/v1/search/torrents", "/v1/torrents/26487"]
    release = result.items[0]
    assert release.external_ids["manifest_declared_file_count"] == 2
    assert len(release.files) == 1

    # Identity resolution is upstream of Gate 6 ranking; attach its resolved
    # identity here to exercise the real provider-to-ranking boundary.
    release.anime_identity = "anilist:1"
    report = build_ranked_report(
        [release],
        anime_identity="anilist:1",
        provider_results=[result],
    )

    assert report["smallest_bluray_batch"] is None
    assert report["diagnostics"]["batch_rejections"] == {
        "incomplete_manifest_file_count": 1
    }
    assert report["diagnostics"]["provider_results"][0]["status"] == "OK"
    assert report["diagnostics"]["eligible_candidates"] == 1
    assert report["best_overall"][0]["provider_ids"]["manifest_declared_file_count"] == 2
    await client.aclose()


def test_rows_from_payload_rejects_mixed_object_and_non_object_rows():
    from anime_picker.providers.normalization import rows_from_payload

    assert rows_from_payload({"results": [{"id": 1}, "invalid"]}) is None
    assert rows_from_payload([{"id": 1}, None]) is None
