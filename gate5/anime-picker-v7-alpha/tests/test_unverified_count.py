from fastapi.testclient import TestClient

from anime_picker.api import create_app
from anime_picker.domain import ProviderResult, ProviderStatus, Release, ReleaseKind
from anime_picker.providers.anilist import AniListCandidate, AniListLookup, AniListTitle
from anime_picker.domain import ExternalId
from anime_picker.providers.seadex import SeaDexLookup


class FakeAniList:
    async def search(self, query):
        return AniListLookup(
            ProviderStatus.OK,
            query,
            candidates=[
                AniListCandidate(
                    101,
                    (ExternalId("anilist", "101"),),
                    AniListTitle(romaji="Example Anime", english="Example Anime"),
                    format="TV",
                    season_year=2024,
                    episodes=12,
                )
            ],
        )


class FakeProvider:
    def __init__(self, name, items):
        self.name = name
        self.items = items

    async def resolve_media_id(self, anilist_id):
        return f"media-{anilist_id}"

    async def resolve_anime_id(self, anilist_id):
        return str(anilist_id + 1000)

    async def search(self, query, **options):
        return ProviderResult(self.name, ProviderStatus.OK, items=list(self.items))


class FakeSeaDex:
    async def lookup(self, anilist_id):
        return SeaDexLookup(ProviderStatus.EMPTY, anilist_id)


def test_unverified_count_reports_total_when_response_list_is_capped():
    releases = []
    for index in range(60):
        verified = index < 6
        releases.append(
            Release(
                provider="nekobt" if index == 0 else "tsukihime",
                title=f"Example Anime S01E{index + 1:02d} WEB-DL",
                size_bytes=1000 + index,
                release_kind=ReleaseKind.WEB,
                season_number=1,
                episodes=[index + 1],
                info_hash=f"{index + 1:040x}",
                external_ids={"raw": {"anilist_id": 101}} if verified else {"raw": {}},
            )
        )
    app = create_app(
        provider_bundle={
            "anilist": FakeAniList(),
            "nekobt": FakeProvider("nekobt", releases[:1]),
            "tsukihime": FakeProvider("tsukihime", releases[1:]),
            "seadex": FakeSeaDex(),
        }
    )
    response = TestClient(app, base_url="http://localhost").post(
        "/api/search",
        json={"query": "Example Anime", "selected_anilist_id": 101, "season_number": 1},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["report"]["diagnostics"]["input_candidates"] == 60
    assert payload["report"]["diagnostics"]["eligible_candidates"] == 6
    assert payload["unverified_count"] == 54
    assert len(payload["unverified_releases"]) == 50
