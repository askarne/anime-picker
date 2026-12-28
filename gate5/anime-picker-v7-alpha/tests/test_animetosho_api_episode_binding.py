from fastapi.testclient import TestClient

from anime_picker.api import create_app
from anime_picker.domain import EpisodeType, ExternalId, ProviderResult, ProviderStatus, Release
from anime_picker.providers.anilist import AniListCandidate, AniListLookup, AniListTitle
from anime_picker.providers.anidb import (
    AniDBAnime, AniDBEpisode, AniDBIdentityMapping, AniDBLookup,
)
from anime_picker.providers.tsukihime import TsukiHimeAnimeIdentity
from anime_picker.providers.seadex import SeaDexLookup


class FakeAniList:
    async def search(self, query):
        candidate = AniListCandidate(101,
            (ExternalId("anilist", "101"), ExternalId("mal", "202")),
            AniListTitle(romaji="Example Anime", english="Example Anime"),
            format="TV", episodes=12)
        return AniListLookup(ProviderStatus.OK, query, candidates=[candidate])


class FakeNeko:
    name = "nekobt"
    async def resolve_media_id(self, anilist_id):
        return None


class FakeTsuki:
    name = "tsukihime"
    async def resolve_anime_identity(self, anilist_id, mal_id):
        return TsukiHimeAnimeIdentity(88, anilist_id, mal_id, 303)
    async def search(self, query, **options):
        return ProviderResult(self.name, ProviderStatus.EMPTY)


class FakeAnimeTosho:
    name = "animetosho_new"
    async def search(self, query, **options):
        assert options["anidb_aid"] == 303
        release = Release(provider=self.name, title="[Group] Example S02E01 1080p",
            size_bytes=1_000_000, seeders=10, episodes=[1], episode_type=EpisodeType.TV,
            external_ids={"raw": {"id": 99, "series": {"anidb_aid": 303, "anidb_eid": 777}},
                "raw_anidb_aid": 303, "raw_anidb_eid": 777})
        return ProviderResult(self.name, ProviderStatus.OK, items=[release])


class FakeAniDB:
    async def get_anime_for_candidate(self, candidate, anidb_id):
        assert anidb_id == 303
        episode = AniDBEpisode(777, EpisodeType.TV, 1, 1, "1")
        anime = AniDBAnime(303, "TV", 12, (), (episode,))
        mapping = AniDBIdentityMapping(101, 303, "mal", "202", "exact test crosswalk")
        return AniDBLookup(ProviderStatus.OK, 303, anime=anime, mapping=mapping)


class FakeSeaDex:
    async def lookup(self, anilist_id):
        return SeaDexLookup(ProviderStatus.EMPTY, anilist_id)


def test_animetosho_single_release_binds_by_exact_anidb_episode_id():
    app = create_app(provider_bundle={
        "anilist": FakeAniList(), "nekobt": FakeNeko(), "tsukihime": FakeTsuki(),
        "animetosho_new": FakeAnimeTosho(), "anidb": FakeAniDB(), "seadex": FakeSeaDex(),
    })
    response = TestClient(app).post("/api/search", json={
        "query": "Example Anime", "selected_anilist_id": 101, "season_number": 2,
    })
    assert response.status_code == 200
    payload = response.json()
    choices = payload["report"]["episode_choices"]
    assert len(choices) == 1
    assert choices[0]["season"] == 2
    assert choices[0]["episode"] == 1
    assert choices[0]["recommended"]["provider"] == "animetosho_new"
    assert "exact-ID single releases" in " ".join(payload["warnings"])
