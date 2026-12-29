import httpx
import pytest

from anime_picker.domain import ProviderStatus
from anime_picker.providers import NekoBTProvider


@pytest.mark.asyncio
async def test_nekobt_fetches_manifest_for_season_pack_without_batch_flag():
    detail_requests = []

    def handler(request):
        if request.url.path == "/api/v1/torrents/search":
            assert request.url.params.get("media_id") == "frieren-s02"
            return httpx.Response(200, json={"data": {"results": [{
                "id": 13161015825677,
                "title": "[DB] Sousou no Frieren 2nd Season (BD 1080p HEVC)",
                "filesize": 6107202578,
                "anilist_id": 182255,
            }], "more": False}})
        if request.url.path == "/api/v1/torrents/13161015825677":
            detail_requests.append(request.url.path)
            return httpx.Response(200, json={"error": False, "data": {
                "id": 13161015825677,
                "title": "[DB] Sousou no Frieren 2nd Season (BD 1080p HEVC)",
                "anilist_id": 182255,
                "media_id": "frieren-s02",
                "media_episode_ids": [306529, 306530],
                "files": [
                    {"path": "Sousou no Frieren S02E01.mkv", "length": 3000000000, "offset": 0},
                    {"path": "Sousou no Frieren S02E02.mkv", "length": 3100000000, "offset": 3000000000},
                ],
            }})
        raise AssertionError(request.url)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await NekoBTProvider(client).search(
            "", media_id="frieren-s02", enrich_batches=True
        )

    assert result.status == ProviderStatus.OK
    assert detail_requests == ["/api/v1/torrents/13161015825677"]
    release = result.items[0]
    assert release.is_batch is True
    assert len(release.files) == 2
    assert release.external_ids["detail_enriched"] is True
    assert release.external_ids["raw_episode_ids"] == [306529, 306530]
    assert release.external_ids["raw"]["anilist_id"] == 182255
    assert release.external_ids["batch_classification_evidence"] == "multi_video_file_manifest"


@pytest.mark.asyncio
async def test_nekobt_preserves_detail_identity_when_manifest_is_empty():
    def handler(request):
        if request.url.path == "/api/v1/torrents/search":
            return httpx.Response(200, json={"data": {"results": [{
                "id": 12345,
                "title": "[Group] Example Season 2 BluRay",
                "filesize": 1000,
            }], "more": False}})
        if request.url.path == "/api/v1/torrents/12345":
            return httpx.Response(200, json={"error": False, "data": {
                "id": 12345,
                "anilist_id": 182255,
                "media_episode_ids": [306529],
                "files": [],
            }})
        raise AssertionError(request.url)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await NekoBTProvider(client).search("", media_id="frieren-s02")

    assert result.status == ProviderStatus.PARTIAL
    release = result.items[0]
    assert release.files == []
    assert release.external_ids["raw"]["anilist_id"] == 182255
    assert release.external_ids["raw_episode_ids"] == [306529]
    assert "empty file manifest" in result.warnings[0]


@pytest.mark.asyncio
async def test_nekobt_does_not_fetch_manifest_for_resolved_single_episode():
    detail_requests = []

    def handler(request):
        if request.url.path == "/api/v1/torrents/search":
            return httpx.Response(200, json={"data": {"results": [{
                "id": 77,
                "title": "[Group] Example S02E03 WEB-DL",
                "filesize": 1000,
            }], "more": False}})
        detail_requests.append(request.url.path)
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await NekoBTProvider(client).search("Example")

    assert result.status == ProviderStatus.OK
    assert detail_requests == []
    assert result.items[0].is_batch is False
    assert result.items[0].episodes == [3]
