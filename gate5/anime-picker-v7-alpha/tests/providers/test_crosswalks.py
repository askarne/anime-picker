import httpx
import pytest
from anime_picker.domain import ProviderStatus
from anime_picker.providers.kitsu import KitsuProvider
from anime_picker.providers.aniworks import AniworksProvider

@pytest.mark.asyncio
async def test_kitsu_exact_reverse_crosswalk():
    def handler(req):
        if req.url.path.endswith("/mappings") and "/anime/" not in req.url.path:
            return httpx.Response(200, json={"data": [{"attributes": {"externalSite": "anilist/anime", "externalId": "42"},
                "relationships": {"item": {"data": {"type": "anime", "id": "7"}}}}]})
        return httpx.Response(200, json={"data": [{"attributes": {"externalSite": "anilist/anime", "externalId": "42"}},
            {"attributes": {"externalSite": "myanimelist/anime", "externalId": "9"}}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await KitsuProvider(client=client).resolve(42)
    assert (result.status, result.kitsu_id, result.mal_id) == (ProviderStatus.OK, "7", "9")

@pytest.mark.asyncio
async def test_kitsu_conflicting_reverse():
    def handler(req):
        if "/anime/" not in req.url.path:
            return httpx.Response(200, json={"data": [{"attributes": {"externalSite": "anilist/anime", "externalId": "42"},
                "relationships": {"item": {"data": {"type": "anime", "id": "7"}}}}]})
        return httpx.Response(200, json={"data": [{"attributes": {"externalSite": "anilist/anime", "externalId": "43"}}]})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await KitsuProvider(client=client).resolve(42)
    assert result.status == ProviderStatus.PARTIAL

@pytest.mark.asyncio
async def test_aniworks_conflict():
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200,
        json=[{"aniworks": 5, "anilist": 42, "mal": 9}, {"aniworks": 6, "anilist": 42, "mal": 9}]))) as client:
        result = await AniworksProvider(client=client).resolve(42, expected_mal_id=9)
    assert result.status == ProviderStatus.PARTIAL
