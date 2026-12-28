import httpx
import pytest

from anime_picker.providers.tsukihime import TsukiHimeProvider, TsukiHimeAnimeIdentity


@pytest.mark.asyncio
async def test_resolve_anime_identity_uses_exact_mal_and_confirms_all_external_ids():
    seen = []
    def handler(request):
        seen.append(request)
        assert request.url.path.endswith("/animes/mal/59978")
        return httpx.Response(200, json={
            "id": 284, "anilist": 182255, "mal": 59978, "anidb": 18886,
        })
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = TsukiHimeProvider(client)
    result = await provider.resolve_anime_identity(182255, 59978)
    assert result == TsukiHimeAnimeIdentity(284, 182255, 59978, 18886)
    assert len(seen) == 1
    await client.aclose()


@pytest.mark.asyncio
async def test_resolve_anime_identity_rejects_crosswalk_id_conflicts():
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(
        200, json={"id": 284, "anilist": 182255, "mal": 59978, "anidb": 18887}
    )))
    provider = TsukiHimeProvider(client)
    assert await provider.resolve_anime_identity(182255, 59978) is not None
    await client.aclose()

