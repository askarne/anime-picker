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



def test_duplicate_provider_names_are_rejected_instead_of_overwriting_results():
    class DuplicateA:
        name = "duplicate"
        async def search(self, query, **options):
            return ProviderResult("duplicate", ProviderStatus.EMPTY)

    class DuplicateB(DuplicateA):
        pass

    with pytest.raises(ValueError, match="unique"):
        SearchOrchestrator([DuplicateA(), DuplicateB()])


@pytest.mark.asyncio
async def test_provider_result_name_mismatch_is_reported_as_invalid_schema():
    class Mislabelled:
        name = "registered-name"
        async def search(self, query, **options):
            return ProviderResult("different-name", ProviderStatus.EMPTY)

    report = await SearchOrchestrator([Mislabelled()]).search("query")
    assert list(report.providers) == ["registered-name"]
    assert report.providers["registered-name"].status == ProviderStatus.INVALID_SCHEMA


@pytest.mark.asyncio
async def test_provider_specific_options_are_not_leaked_to_other_adapters():
    class PrivateProvider:
        name = "private"
        async def search(self, query, *, ssid=None):
            assert ssid == "private-token"
            return ProviderResult(self.name, ProviderStatus.OK)

    class PublicProvider:
        name = "public"
        async def search(self, query):
            return ProviderResult(self.name, ProviderStatus.OK)

    report = await SearchOrchestrator([PrivateProvider(), PublicProvider()]).search(
        "query", provider_options={"private": {"ssid": "private-token"}}
    )
    assert report.providers["private"].status == ProviderStatus.OK
    assert report.providers["public"].status == ProviderStatus.OK


@pytest.mark.asyncio
async def test_provider_options_reject_unknown_provider_names():
    with pytest.raises(ValueError, match="unknown providers"):
        await SearchOrchestrator([GoodProvider()]).search(
            "query", provider_options={"missing": {"token": "x"}}
        )


@pytest.mark.asyncio
async def test_provider_options_reject_non_mapping_values_even_when_empty():
    with pytest.raises(TypeError, match="provider_options must map"):
        await SearchOrchestrator([GoodProvider()]).search("query", provider_options=[])
