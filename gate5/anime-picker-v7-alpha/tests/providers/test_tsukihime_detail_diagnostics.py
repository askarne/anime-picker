import httpx
import pytest

from anime_picker.domain import ProviderStatus
from anime_picker.providers import TsukiHimeProvider


@pytest.mark.asyncio
async def test_tsukihime_preserves_detail_identity_metadata_with_empty_manifest():
    def handler(request):
        if request.url.path.endswith("/search/torrents") or request.url.path == "/v1/torrents":
            return httpx.Response(200, json={"results": [{
                "id": 366,
                "name": "[Group] Example S02 Batch WEB-DL",
                "totalsize": 9000,
                "filecount": 10,
            }]})
        return httpx.Response(200, json={"error": False, "data": {
            "id": 366,
            "anime": {"anilist_id": 182255},
            "files": [],
        }})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Example")
    await client.aclose()

    assert result.status == ProviderStatus.PARTIAL
    assert result.items[0].external_ids["raw"]["anime"]["anilist_id"] == 182255
    assert result.items[0].files == []
    assert result.warnings == [
        "batch 366: detail endpoint returned an empty file manifest"
    ]


@pytest.mark.asyncio
async def test_tsukihime_keeps_detail_metadata_when_manifest_is_normalized():
    def handler(request):
        if request.url.path.endswith("/search/torrents") or request.url.path == "/v1/torrents":
            return httpx.Response(200, json={"results": [{
                "id": 367,
                "name": "[Group] Example S02 Batch WEB-DL",
                "totalsize": 9000,
                "filecount": 1,
            }]})
        return httpx.Response(200, json={"error": False, "data": {
            "id": 367,
            "name": "[Group] Example S02 Batch WEB-DL",
            "anime": {"anilist_id": 182255},
            "files": [{"filename": "Example.S02E01.mkv", "size": 9000}],
        }})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Example")
    await client.aclose()

    assert result.status == ProviderStatus.OK
    assert result.items[0].external_ids["raw"]["anime"]["anilist_id"] == 182255
    assert result.items[0].external_ids["detail_enriched"] is True
    assert result.items[0].files[0].path == "Example.S02E01.mkv"


@pytest.mark.asyncio
async def test_tsukihime_fetches_manifest_for_season_pack_without_batch_hint():
    detail_requests = []

    def handler(request):
        if request.url.path.endswith("/search/torrents") or request.url.path == "/v1/torrents":
            return httpx.Response(200, json={"results": [{
                "id": 368,
                "name": "[DB] Sousou no Frieren 2nd Season | Frieren: Beyond Journey's End Season 2 [Dual Audio BD1080p]",
                "totalsize": 9000,
            }]})
        detail_requests.append(request.url.path)
        return httpx.Response(200, json={"error": False, "data": {
            "id": 368,
            "name": "[DB] Sousou no Frieren 2nd Season | Frieren: Beyond Journey's End Season 2 [Dual Audio BD1080p]",
            "files": [
                {"filename": "[DB]Sousou no Frieren 2nd Season_-_01_(Dual Audio).mkv", "length": 4000},
                {"filename": "[DB]Sousou no Frieren 2nd Season_-_02_(Dual Audio).mkv", "length": 5000},
            ],
        }})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Sousou no Frieren", anime_id="284")
    await client.aclose()

    release = result.items[0]
    assert detail_requests == ["/v1/torrents/368"]
    assert release.season_number == 2
    assert release.is_batch is True
    assert len(release.files) == 2
    assert release.external_ids["detail_enriched"] is True
    assert release.external_ids["batch_classification_evidence"] == "multi_video_file_manifest"


@pytest.mark.asyncio
async def test_tsukihime_does_not_fetch_manifest_for_episode_release():
    detail_requests = []

    def handler(request):
        if request.url.path.endswith("/search/torrents") or request.url.path == "/v1/torrents":
            return httpx.Response(200, json={"results": [{
                "id": 369,
                "name": "[Subs] Sousou no Frieren S02E03 WEB-DL",
                "totalsize": 9000,
            }]})
        detail_requests.append(request.url.path)
        return httpx.Response(200, json={"error": False, "data": {"id": 369, "files": []}})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await TsukiHimeProvider(client).search("Sousou no Frieren", anime_id="284")
    await client.aclose()

    assert detail_requests == []
    assert result.items[0].is_batch is False
    assert result.items[0].episodes == [3]
