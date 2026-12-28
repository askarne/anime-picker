import httpx
import pytest

from anime_picker.domain import ProviderStatus
from anime_picker.providers import TsukiHimeProvider


@pytest.mark.asyncio
async def test_tsukihime_preserves_detail_identity_metadata_with_empty_manifest():
    def handler(request):
        if request.url.path.endswith("/search/torrents"):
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
        if request.url.path.endswith("/search/torrents"):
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
