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
                ("/api/v1/auth/token", "ApiKey permanent-secret"),
                ("/api/v1/torrents/search", "Bearer initial-secret"),
                ("/api/v1/torrents/search", "Bearer rotated-secret"),
            ]
            assert "rotated-secret" not in str(first)
    asyncio.run(run())


def test_anirena_search_hydrates_documented_detail_manifest_and_size():
    async def run():
        seen = []
        torrent_id = "550e8400-e29b-41d4-a716-446655440000"

        def handler(request):
            seen.append((request.method, request.url.path))
            if request.url.path.endswith("/auth/token"):
                return httpx.Response(200, json={"token": "test-token", "expires_in": 3600})
            if request.url.path.endswith("/torrents/search"):
                return httpx.Response(200, json={"torrents": [{
                    "id": torrent_id,
                    "title": "Sousou no Frieren S02E01 [1080p WEB]",
                    "info_hash_v1": "a" * 40,
                    "size_fmt": "1.4 GB",
                    "magnet": "magnet:?xt=urn:btih:" + "a" * 40,
                }]})
            if request.url.path.endswith("/torrent/" + torrent_id):
                return httpx.Response(200, headers={"X-New-Token": "rotated-detail-token"},
                    json={
                        "id": torrent_id,
                        "title": "Sousou no Frieren S02 batch [1080p WEB]",
                        "info_hash_v1": "a" * 40,
                        "size_fmt": "1.4 GB",
                        "files": [
                            {"path": "Sousou no Frieren S02E01.mkv", "size": 700_000_000},
                            {"path": "Sousou no Frieren S02E02.mkv", "size": 800_000_000},
                        ],
                    })
            return httpx.Response(404)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = AniRenaProvider(client=client, api_key="permanent-secret")
            result = await provider.search("Frieren", limit=1)
            assert result.status == ProviderStatus.OK
            assert len(result.items) == 1
            release = result.items[0]
            assert release.info_hash == "a" * 40
            assert release.size_bytes == 1_502_313_267
            assert release.is_batch is True
            assert [item.path for item in release.files] == [
                "Sousou no Frieren S02E01.mkv",
                "Sousou no Frieren S02E02.mkv",
            ]
            assert [item.size_bytes for item in release.files] == [700_000_000, 800_000_000]
            assert seen == [
                ("POST", "/api/v1/auth/token"),
                ("POST", "/api/v1/torrents/search"),
                ("GET", "/api/v1/torrent/" + torrent_id),
            ]
    asyncio.run(run())
