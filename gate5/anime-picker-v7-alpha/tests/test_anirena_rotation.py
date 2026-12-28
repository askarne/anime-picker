import asyncio
import httpx
from anime_picker.domain import ProviderStatus
from anime_picker.providers.anirena import AniRenaProvider


def test_anirena_rotated_token_is_reused_without_exposure():
    async def run():
        seen = []
        def handler(request):
            seen.append(request.headers.get("Authorization"))
            if len(seen) == 1:
                return httpx.Response(200, headers={"X-New-Token": "rotated-secret"},
                    json={"torrents": [{"id": 1, "title": "Example"}]})
            return httpx.Response(200, json={"torrents": []})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = AniRenaProvider(client=client)
            first = await provider.search("Example", token="initial-secret")
            second = await provider.search("Example")
            assert first.status == ProviderStatus.OK
            assert second.status == ProviderStatus.EMPTY
            assert seen == ["Bearer initial-secret", "Bearer rotated-secret"]
            assert "rotated-secret" not in str(first)
    asyncio.run(run())
