import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import httpx
from anime_picker.providers.base import HttpProvider
from anime_picker.providers.tokyotosho import TokyoToshoProvider
from anime_picker.domain import ProviderStatus


def test_retry_after_seconds_and_http_date():
    def response(value):
        return httpx.Response(429, headers={"Retry-After": value})
    assert HttpProvider._retry_after(response("12")) == 12
    assert HttpProvider._retry_after(response("NaN")) is None
    assert HttpProvider._retry_after(response("invalid")) is None
    future = format_datetime(datetime.now(timezone.utc) + timedelta(minutes=2), usegmt=True)
    assert 110 < HttpProvider._retry_after(response(future)) <= 120
    past = format_datetime(datetime.now(timezone.utc) - timedelta(minutes=2), usegmt=True)
    assert HttpProvider._retry_after(response(past)) == 0


def test_discovered_feed_is_scoped_to_search():
    async def run():
        def handler(request):
            if request.url.path == "/":
                return httpx.Response(200, text='<link rel="alternate" type="application/rss+xml" href="/feed">')
            if request.url.path == "/feed":
                assert request.url.params["terms"] == "Example"
                return httpx.Response(200, text='<rss><channel><item><title>Example</title><link>https://www.tokyotosho.info/details.php?id=7</link></item></channel></rss>')
            return httpx.Response(404)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await TokyoToshoProvider(client=client).search("Example")
            assert result.status == ProviderStatus.PARTIAL
            assert result.items[0].title == "Example"
    asyncio.run(run())


def test_provider_diagnostics_use_provider_specific_search_contracts():
    from fastapi.testclient import TestClient
    from anime_picker.api import create_app
    from anime_picker.providers.anilist import AniListLookup, AniListCandidate, AniListTitle
    from anime_picker.domain import ExternalId, ProviderStatus

    class AniList:
        async def search(self, query, *, page=1, per_page=10):
            assert per_page == 1
            return AniListLookup(ProviderStatus.OK, query, candidates=[
                AniListCandidate(1, (ExternalId("anilist", "1"),), AniListTitle(romaji="Example"))
            ])

    class Neko:
        async def search(self, query, *, limit=50, max_pages=20):
            assert limit == 1 and max_pages == 1
            return type("Result", (), {"status": ProviderStatus.EMPTY, "items": [], "error": None})()

    class SeaDex:
        async def search(self, query, **options):
            raise AssertionError("title-only SeaDex probe must not run")

    app = create_app(provider_bundle={"anilist": AniList(), "nekobt": Neko(), "seadex": SeaDex()})
    with TestClient(app) as client:
        response = client.post("/api/providers/test", json={"query": "Example Anime"})
    assert response.status_code == 200
    rows = {row["provider"]: row for row in response.json()["results"]}
    assert rows["anilist"]["status"] == "CONNECTED"
    assert rows["anilist"]["received"] == 1
    assert rows["nekobt"]["status"] == "CONNECTED"
    assert rows["seadex"]["status"] == "SKIPPED"
    assert "verified AniList ID" in rows["seadex"]["message"]
