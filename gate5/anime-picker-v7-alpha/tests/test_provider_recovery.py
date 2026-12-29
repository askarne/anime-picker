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
