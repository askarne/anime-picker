import asyncio
import httpx
from anime_picker.domain import ProviderStatus
from anime_picker.providers.anirena import AniRenaProvider


def test_anirena_rotated_token_is_reused_without_exposure():
    async def run():
        seen = []
        def handler(request):
            seen.append((request.url.path, request.headers.get("Authorization")))
            if request.url.path.endswith("/auth/token"):
                return httpx.Response(200, json={"token": "initial-secret", "expires_in": 3600})
            if len([x for x in seen if x[0].endswith("/torrents/search")]) == 1:
                return httpx.Response(200, headers={"X-New-Token": "rotated-secret"},
                    json={"torrents": [{"id": 1, "title": "Example"}]})
            return httpx.Response(200, json={"torrents": []})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = AniRenaProvider(client=client, api_key="permanent-secret")
            first = await provider.search("Example")
            second = await provider.search("Example")
            assert first.status == ProviderStatus.OK
            assert second.status == ProviderStatus.EMPTY
            assert seen == [
                ("https://www.anirena.com/api/v1/auth/token", "ApiKey permanent-secret"),
                ("https://www.anirena.com/api/v1/torrents/search", "Bearer initial-secret"),
                ("https://www.anirena.com/api/v1/torrents/search", "Bearer rotated-secret"),
            ]
            assert "rotated-secret" not in str(first)
    asyncio.run(run())
