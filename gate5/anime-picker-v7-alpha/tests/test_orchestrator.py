import asyncio
import pytest
from anime_picker.domain import ProviderResult, ProviderStatus
from anime_picker.orchestrator import SearchOrchestrator

class GoodProvider:
    name = "good"
    async def search(self, query, **options):
        return ProviderResult("good", ProviderStatus.EMPTY)

class BrokenProvider:
    name = "broken"
    async def search(self, query, **options):
        raise RuntimeError("secret-bearing exception should not leak")

class SlowProvider:
    name = "slow"
    async def search(self, query, **options):
        await asyncio.sleep(0.1)
        return ProviderResult("slow", ProviderStatus.EMPTY)

@pytest.mark.asyncio
async def test_one_provider_failure_does_not_abort_others():
    report = await SearchOrchestrator([GoodProvider(), BrokenProvider()]).search("query")
    assert report.providers["good"].status == ProviderStatus.EMPTY
    assert report.providers["broken"].status == ProviderStatus.ERROR
    assert "secret" not in report.providers["broken"].error

@pytest.mark.asyncio
async def test_provider_timeout_is_reported_independently():
    report = await SearchOrchestrator([SlowProvider()], timeout_seconds=0.01).search("query")
    assert report.providers["slow"].status == ProviderStatus.UNAVAILABLE
    assert report.providers["slow"].error == "Provider request timed out"

@pytest.mark.asyncio
async def test_query_is_bounded():
    class Capture:
        name = "capture"
        async def search(self, query, **options):
            assert len(query) == 200
            return ProviderResult("capture", ProviderStatus.EMPTY)
    await SearchOrchestrator([Capture()]).search("x" * 500)
