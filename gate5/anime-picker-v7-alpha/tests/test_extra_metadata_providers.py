import asyncio
import httpx
from anime_picker.domain import ProviderStatus
from anime_picker.providers.mal import MalProvider
from anime_picker.providers.tenrai import TenraiProvider
from anime_picker.providers.jikan import JikanProvider


def test_mal_exact_id_and_client_header():
    async def run():
        def handler(request):
            assert request.headers["X-MAL-CLIENT-ID"] == "test-client"
            assert request.url.path == "/v2/anime/123"
            return httpx.Response(200, json={"id": 123, "num_episodes": 12})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = MalProvider(client=client)
            result = await provider.anime(123, client_id="test-client")
            assert result.status == ProviderStatus.OK
            assert result.data["num_episodes"] == 12
    asyncio.run(run())


def test_mal_rejects_mismatched_id_and_missing_credentials():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"id": 456})
        )) as client:
            provider = MalProvider(client=client)
            assert (await provider.anime(123, client_id="")).status == ProviderStatus.AUTH_REQUIRED
            assert (await provider.anime(123, client_id="test")).status == ProviderStatus.INVALID_SCHEMA
    asyncio.run(run())


def test_tenrai_episode_pagination_and_rate_limit():
    async def run():
        def handler(request):
            assert request.url.host == "api.tenrai.org"
            if request.url.params["page"] == "1":
                return httpx.Response(200, json={"data": [{"mal_id": 1, "title": "One"}],
                    "pagination": {"has_next_page": True}})
            return httpx.Response(429, headers={"Retry-After": "5"})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await TenraiProvider(client=client).episodes(123)
            assert result.status == ProviderStatus.PARTIAL
            assert len(result.episodes) == 1
            assert result.retry_after_seconds == 5
    asyncio.run(run())


def test_public_jikan_is_disabled_but_self_hosted_endpoint_can_be_used():
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={"data": [],
                "pagination": {"has_next_page": False}})
        )) as client:
            disabled = await JikanProvider(client=client).episodes(123)
            assert disabled.status == ProviderStatus.DISABLED
            custom = await JikanProvider(client=client, base_url="https://jikan.internal/v4").episodes(123)
            assert custom.status == ProviderStatus.EMPTY
    asyncio.run(run())
