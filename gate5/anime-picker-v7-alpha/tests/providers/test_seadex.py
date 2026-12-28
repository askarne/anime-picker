import json
from pathlib import Path

import httpx
import pytest

from anime_picker.domain import ProviderStatus, SeaDexState
from anime_picker.providers import SeaDexProvider

FIXTURE = Path(__file__).parents[1] / "fixtures" / "seadex" / "entries.json"


@pytest.mark.asyncio
async def test_seadex_uses_anilist_filter_and_expands_torrents():
    payload = json.loads(FIXTURE.read_text())
    seen = {}

    def handler(request):
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=payload)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await SeaDexProvider(client).lookup(1)

    assert result.status == ProviderStatus.OK
    assert len(result.entries) == 1
    assert len(result.torrents) == 2
    assert seen["params"]["filter"] == "alID=1"
    assert seen["params"]["expand"] == "trs"
    assert result.torrents[0].state == SeaDexState.BEST
    assert result.torrents[1].state == SeaDexState.ALT
    await client.aclose()


@pytest.mark.asyncio
async def test_seadex_redacted_private_hash_never_becomes_magnet():
    payload = json.loads(FIXTURE.read_text())
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.torrents[1].info_hash == "<redacted>"
    assert result.torrents[1].downloadable_magnet == ""
    await client.aclose()


@pytest.mark.asyncio
async def test_seadex_preserves_retry_after():
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(429, headers={"Retry-After": "23"})
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.RATE_LIMITED
    assert result.retry_after_seconds == 23
    await client.aclose()


@pytest.mark.asyncio
async def test_seadex_rejects_unknown_payload_shape():
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json={"records": []})
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
async def test_seadex_does_not_infer_unmuxed_from_empty_torrent_list():
    payload = {"items": [{"id": "entry-1", "alID": 1, "expand": {"trs": []}}]}
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.OK
    assert result.torrents == []
    await client.aclose()


def test_seadex_torrent_size_falls_back_to_file_lengths():
    from anime_picker.providers.seadex import SeaDexProvider

    torrent = SeaDexProvider._parse_torrent({
        "id": "torrent-2",
        "infoHash": "a" * 40,
        "files": [
            {"name": "one.mkv", "length": 1200},
            {"name": "two.mkv", "length": "800"},
            {"name": "invalid.mkv", "length": True},
        ],
    })
    assert torrent is not None
    assert torrent.size_bytes == 2000


@pytest.mark.asyncio
async def test_seadex_preserves_entry_level_theoretical_best_and_incomplete_metadata():
    payload = {
        "items": [{
            "id": "entry-editorial-001",
            "alID": 1,
            "theoreticalBest": "[Example-Subs] Hypothetical Best Release",
            "incomplete": True,
            "notes": "Comparison is still being completed.",
            "expand": {"trs": []},
        }]
    }
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)

    assert result.status == ProviderStatus.OK
    assert result.torrents == []
    entry = result.entries[0]
    assert entry.theoretical_best == "[Example-Subs] Hypothetical Best Release"
    assert entry.incomplete is True
    assert entry.notes == "Comparison is still being completed."
    await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field,value",
    [
        ("theoreticalBest", ["not", "a", "string"]),
        ("incomplete", "true"),
        ("notes", {"unexpected": "object"}),
    ],
)
async def test_seadex_rejects_invalid_entry_level_metadata_types(field, value):
    payload = {
        "items": [{
            "id": "entry-invalid-001",
            "alID": 1,
            field: value,
            "expand": {"trs": []},
        }]
    }
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "field,value",
    [
        ("isBest", "true"),
        ("dualAudio", 1),
        ("releaseGroup", {"name": "bad-shape"}),
        ("tracker", ["Nyaa"]),
        ("url", 7),
        ("infoHash", ["not", "a", "hash"]),
        ("size", -1),
        ("size", 1.5),
        ("files", "not-an-array"),
    ],
)
async def test_seadex_rejects_malformed_optional_torrent_fields(field, value):
    payload = {
        "items": [{
            "id": "entry-1",
            "alID": 1,
            "expand": {
                "trs": [{
                    "id": "torrent-1",
                    "infoHash": "a" * 40,
                    "isBest": True,
                    "files": [{"name": "one.mkv", "length": 100}],
                    "size": 100,
                    field: value,
                }]
            },
        }]
    }
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_id", [True, 1.5, "not-an-id"])
async def test_seadex_rejects_malformed_anilist_identity_type(bad_id):
    payload = {"items": [{
        "id": "entry-1",
        "alID": bad_id,
        "expand": {"trs": []},
    }]}
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
async def test_seadex_rejects_missing_expanded_torrent_relation():
    payload = {"items": [{"id": "entry-1", "alID": 1, "expand": {}}]}
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()


@pytest.mark.asyncio
async def test_seadex_rejects_invalid_file_rows_instead_of_dropping_them():
    payload = {"items": [{
        "id": "entry-1",
        "alID": 1,
        "expand": {"trs": [{
            "id": "torrent-1",
            "files": [{"name": "one.mkv", "length": 100}, "bad-row"],
        }]},
    }]}
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)
    ))
    result = await SeaDexProvider(client).lookup(1)
    assert result.status == ProviderStatus.INVALID_SCHEMA
    await client.aclose()
