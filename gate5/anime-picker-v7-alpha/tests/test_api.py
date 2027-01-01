import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from fastapi.testclient import TestClient
from anime_picker.api import create_app
from anime_picker.domain import EpisodeType, ExternalId, FileEntry, ProviderResult, ProviderStatus, Release, ReleaseKind
from anime_picker.episode_resolver import EpisodeBinding
from anime_picker.providers.anidb import AniDBLookup, map_from_anidb_xml, parse_anime_xml
from anime_picker.providers.tsukihime import TsukiHimeAnimeIdentity
from anime_picker.providers.anilist import AniListCandidate, AniListLookup, AniListTitle
from anime_picker.providers.seadex import SeaDexEntry, SeaDexLookup, SeaDexTorrent

class FakeAniList:
    async def search(self, query):
        return AniListLookup(ProviderStatus.OK, query, candidates=[
            AniListCandidate(101, (ExternalId("anilist", "101"),), AniListTitle(romaji="Example Anime", english="Example Anime"), format="TV", season_year=2024, episodes=12),
            AniListCandidate(202, (ExternalId("anilist", "202"),), AniListTitle(romaji="Example Anime 2", english="Example Anime 2"), format="TV", season_year=2025, episodes=12),
        ])

class FakeProvider:
    def __init__(self, name, items):
        self.name, self.items, self.calls = name, items, []
        self.resolution_calls = []
    async def resolve_media_id(self, anilist_id):
        self.resolution_calls.append(("media", anilist_id))
        return f"media-{anilist_id}"
    async def resolve_anime_id(self, anilist_id):
        self.resolution_calls.append(("anime", anilist_id))
        return str(anilist_id + 1000)
    async def search(self, query, **options):
        self.calls.append((query, options))
        return ProviderResult(self.name, ProviderStatus.OK, items=list(self.items))

class FakeSeaDex:
    async def lookup(self, anilist_id):
        return SeaDexLookup(ProviderStatus.EMPTY, anilist_id)

def make_client(releases=None):
    rows = releases or []
    nekobt, tsukihime = FakeProvider("nekobt", rows[:1]), FakeProvider("tsukihime", rows[1:])
    app = create_app(provider_bundle={"anilist": FakeAniList(), "nekobt": nekobt,
        "tsukihime": tsukihime, "seadex": FakeSeaDex()})
    return TestClient(app, base_url="http://localhost"), nekobt, tsukihime

def test_anilist_id_extraction_recurses_through_nested_arrays():
    from anime_picker.api import _anilist_ids

    assert _anilist_ids({
        "data": [{"metadata": [{"anilist_id": "182255"}]}, {"anilist_ids": [101, "202"]}]
    }) == {101, 202, 182255}
    assert _anilist_ids({"anilist_id": True, "anilist_ids": [0, -1, "invalid"]}) == set()


def test_health_and_provider_status():
    client, _, _ = make_client()
    assert client.get("/healthz").json()["status"] == "ok"
    assert client.get("/api/providers/status").json() == {"providers": []}

def test_candidates_return_alternatives_without_auto_confirmation():
    client, _, _ = make_client()
    payload = client.post("/api/meta/candidates", json={"query": "Example Anime"}).json()
    assert payload["status"] in {"NEEDS_CONFIRMATION", "AMBIGUOUS"}
    assert len(payload["candidates"]) == 2

def test_search_rejects_candidate_not_in_current_anilist_results():
    client, _, _ = make_client()
    response = client.post("/api/search", json={"query": "Example Anime", "selected_anilist_id": 999})
    assert response.status_code == 409

def test_search_only_ranks_exact_matching_anilist_identity_and_redacts_magnet():
    verified = Release("nekobt", "Example Anime S01E01 WEB-DL", 1000,
        release_kind=ReleaseKind.WEB, season_number=1, episodes=[1], info_hash="a" * 40,
        external_ids={"raw": {"media": {"anilist_id": 101}}})
    unverified = Release("tsukihime", "Example Anime S01E01 WEB-DL", 900,
        release_kind=ReleaseKind.WEB, season_number=1, episodes=[1], info_hash="b" * 40,
        external_ids={"raw": {"anime": {"id": 101}}})
    client, nekobt, tsukihime = make_client([verified, unverified])
    response = client.post("/api/search", json={"query": "Example Anime",
        "selected_anilist_id": 101, "season_number": 1})
    assert response.status_code == 200
    payload = response.json()
    assert payload["identity"]["identity_key"] == "anilist:101"
    assert payload["report"]["diagnostics"]["input_candidates"] == 2
    assert payload["report"]["diagnostics"]["eligible_candidates"] == 1
    assert len(payload["unverified_releases"]) == 1
    assert payload["unverified_releases"][0]["identity_verified"] is False
    assert len(payload["report"]["best_overall"]) == 1
    assert payload["report"]["best_overall"][0]["provider"] == "nekobt"
    assert "magnet:?xt=" not in response.text
    assert "private_magnet" not in response.text
    assert nekobt.calls and tsukihime.calls
    assert nekobt.calls[0][1]["media_id"] == "media-101"
    assert tsukihime.calls[0][1]["anime_id"] == "1101"
    assert nekobt.resolution_calls == [("media", 101)]
    assert tsukihime.resolution_calls == [("anime", 101)]

def test_provider_options_are_isolated(monkeypatch):
    monkeypatch.delenv("NEKOBT_API_KEY", raising=False)
    monkeypatch.delenv("NEKOBT_SSID", raising=False)
    client, nekobt, tsukihime = make_client([])
    response = client.post("/api/search", json={"query": "Example Anime", "selected_anilist_id": 101})
    assert response.status_code == 200
    assert nekobt.calls[0][1].get("limit") == 30
    assert "ssid" not in nekobt.calls[0][1]
    assert nekobt.calls[0][1]["media_id"] == "media-101"
    assert tsukihime.calls[0][1].get("limit") == 30
    assert "ssid" not in tsukihime.calls[0][1]
    assert tsukihime.calls[0][1]["anime_id"] == "1101"

def test_search_uses_documented_title_discovery_when_native_crosswalk_is_unavailable(monkeypatch):
    # This test verifies the unauthenticated public-search path. Do not let
    # developer-local .env credentials leak into provider options or make the
    # result depend on the machine running the test.
    monkeypatch.delenv("NEKOBT_API_KEY", raising=False)
    monkeypatch.delenv("NEKOBT_SSID", raising=False)

    class NoResolver:
        def __init__(self, name):
            self.name = name
            self.calls = []
        async def search(self, query, **options):
            self.calls.append((query, options))
            return ProviderResult(self.name, ProviderStatus.EMPTY)

    nekobt, tsukihime = NoResolver("nekobt"), NoResolver("tsukihime")
    app = create_app(provider_bundle={"anilist": FakeAniList(), "nekobt": nekobt,
        "tsukihime": tsukihime, "seadex": FakeSeaDex()})
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Example Anime", "selected_anilist_id": 101
    })
    assert response.status_code == 200
    assert nekobt.calls == [("Example", {"limit": 30})]
    assert tsukihime.calls == [("Example", {"limit": 30})]
    statuses = {item["provider"]: item for item in response.json()["provider_status"]}
    assert statuses["nekobt"]["status"] == "EMPTY"
    assert statuses["tsukihime"]["status"] == "EMPTY"
    assert any("Only exact AniList metadata can verify" in warning
               for warning in statuses["nekobt"]["warnings"])
    assert any("Only exact AniList metadata can verify" in warning
               for warning in statuses["tsukihime"]["warnings"])


def test_provider_query_uses_specific_title_token_without_dropping_identity_scope():
    from anime_picker.api import _provider_search_query

    candidate = AniListCandidate(
        182255, (ExternalId("anilist", "182255"),),
        AniListTitle(romaji="Sousou no Frieren 2nd Season",
                     english="Frieren: Beyond Journey's End Season 2",
                     native="葬送のフリーレン 第2期"),
        format="TV",
    )
    assert _provider_search_query("Sousou no Frieren 2nd Season", candidate) == "Frieren"

def test_provider_query_never_uses_a_shared_token_from_anilist_synonyms():
    from anime_picker.api import _provider_search_query

    candidate = AniListCandidate(
        189513, (ExternalId("anilist", "189513"),),
        AniListTitle(
            romaji="Sousou no Frieren: ●● no Mahou Part 2",
            english="Frieren: Beyond Journey's End Mini Anime Part 2",
        ),
        synonyms=("Sousou no Frieren: Marumaru no Mahou", "Hitoribocchi no Marumaru Seikatsu"),
        format="ONA",
    )
    # The typed query is the safest broad-recall term. Do not select "Marumaru"
    # from synonyms: it is shared with an unrelated anime title.
    assert _provider_search_query("Frieren", candidate) == "Frieren"


def test_search_rejects_invalid_selected_anilist_id():
    client, _, _ = make_client()
    response = client.post("/api/search", json={"query": "Example Anime", "selected_anilist_id": 0})
    assert response.status_code == 422

def test_candidates_reject_invalid_query_length():
    client, _, _ = make_client()
    response = client.post("/api/meta/candidates", json={"query": "x"})
    assert response.status_code == 422


def test_homepage_serves_the_browser_ui():
    client, _, _ = make_client()
    response = client.get("/")
    assert response.status_code == 200
    assert "Anime Picker" in response.text
    assert "Find candidates" in response.text


class UnavailableAniList:
    async def search(self, query):
        return AniListLookup(ProviderStatus.RATE_LIMITED, query, error="rate limited", retry_after_seconds=3)


def test_search_surfaces_anilist_rate_limit_as_service_unavailable():
    app = create_app(provider_bundle={"anilist": UnavailableAniList(),
        "nekobt": FakeProvider("nekobt", []), "tsukihime": FakeProvider("tsukihime", []),
        "seadex": FakeSeaDex()})
    client = TestClient(app, base_url="http://localhost")
    response = client.post("/api/search", json={"query": "Example Anime", "selected_anilist_id": 101})
    assert response.status_code == 503
    assert response.json()["detail"]["status"] == "RATE_LIMITED"
    assert response.json()["detail"]["retry_after_seconds"] == 3


class CuratedSeaDex:
    async def lookup(self, anilist_id):
        return SeaDexLookup(ProviderStatus.OK, anilist_id, entries=[
            SeaDexEntry("entry-101", anilist_id, (
                SeaDexTorrent("torrent-101", info_hash="a" * 40, is_best=True),
            )),
        ])


def test_search_applies_seadex_only_by_exact_btih_after_identity_confirmation():
    release = Release("nekobt", "Example Anime S01E01 WEB-DL", 1000,
        release_kind=ReleaseKind.WEB, season_number=1, episodes=[1], info_hash="a" * 40,
        external_ids={"raw": {"media": {"anilist_id": 101}}})
    nekobt = FakeProvider("nekobt", [release])
    app = create_app(provider_bundle={"anilist": FakeAniList(), "nekobt": nekobt,
        "tsukihime": FakeProvider("tsukihime", []), "seadex": CuratedSeaDex()})
    client = TestClient(app, base_url="http://localhost")
    response = client.post("/api/search", json={"query": "Example Anime", "selected_anilist_id": 101})
    assert response.status_code == 200
    assert response.json()["report"]["best_overall"][0]["seadex_state"] == "BEST"


def test_homepage_sets_baseline_security_headers():
    client, _, _ = make_client()
    response = client.get("/")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_api_rate_limit_is_per_ip_and_returns_retry_after(monkeypatch):
    monkeypatch.setenv("ANIME_PICKER_RATE_LIMIT", "2")
    monkeypatch.setenv("ANIME_PICKER_RATE_WINDOW_SECONDS", "60")
    client, _, _ = make_client()
    first = client.get("/api/providers/status")
    second = client.get("/api/providers/status")
    third = client.get("/api/providers/status")
    assert first.status_code == 200
    assert first.headers["x-ratelimit-limit"] == "2"
    assert first.headers["x-ratelimit-remaining"] == "1"
    assert first.headers["cache-control"] == "no-store"
    assert second.status_code == 200
    assert second.headers["x-ratelimit-remaining"] == "0"
    assert third.status_code == 429
    assert int(third.headers["retry-after"]) >= 1
    assert third.headers["x-ratelimit-remaining"] == "0"
    # Health checks are deliberately outside the API quota.
    assert client.get("/healthz").status_code == 200


def test_ui_assets_are_external_and_strict_csp_is_enforced():
    client, _, _ = make_client()
    page = client.get("/")
    css = client.get("/static/app.css")
    js = client.get("/static/app.js")
    assert page.status_code == css.status_code == js.status_code == 200
    assert '<style>' not in page.text
    assert '<script>' not in page.text
    assert 'src="/static/app.js" defer' in page.text
    assert 'href="/static/app.css"' in page.text
    policy = page.headers["content-security-policy"]
    assert "default-src 'self'" in policy
    assert "script-src 'self'" in policy
    assert "style-src 'self'" in policy
    assert "object-src 'none'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "unsafe-inline" not in policy
    assert "unsafe-eval" not in policy
    assert "Content-Security-Policy" in js.headers


def test_api_rejects_untrusted_host_header():
    client, _, _ = make_client()
    rejected = client.get("/healthz", headers={"host": "attacker.example"})
    accepted = client.get("/healthz", headers={"host": "localhost"})
    assert rejected.status_code == 400
    assert accepted.status_code == 200


def test_openapi_schema_remains_available_without_csp_blocked_swagger_ui():
    client, _, _ = make_client()
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert schema.json()["info"]["title"] == "Anime Picker API"


def test_search_concurrency_is_bounded_and_returns_retry_after(monkeypatch):
    monkeypatch.setenv("ANIME_PICKER_SEARCH_MAX_CONCURRENCY", "1")
    started = Event()

    class SlowProvider:
        def __init__(self, name):
            self.name = name

        async def resolve_media_id(self, anilist_id):
            return "s-test"

        async def resolve_anime_id(self, anilist_id):
            return "284"

        async def search(self, query, **options):
            started.set()
            await asyncio.sleep(0.35)
            return ProviderResult(self.name, ProviderStatus.EMPTY, items=[])

    app = create_app(provider_bundle={
        "anilist": FakeAniList(),
        "nekobt": SlowProvider("nekobt"),
        "tsukihime": SlowProvider("tsukihime"),
        "seadex": FakeSeaDex(),
    })
    first_client, second_client = TestClient(app, base_url="http://localhost"), TestClient(app, base_url="http://localhost")
    payload = {"query": "Example Anime", "selected_anilist_id": 101}

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(first_client.post, "/api/search", json=payload)
        assert started.wait(timeout=3)
        rejected = second_client.post("/api/search", json=payload)
        assert rejected.status_code == 503
        assert rejected.headers["retry-after"] == "2"
        assert rejected.headers["content-security-policy"].startswith("default-src 'self'")
        assert rejected.headers["cache-control"] == "no-store"
        assert first.result(timeout=5).status_code == 200


FRIEREN_S02_XML = (Path(__file__).parent / "fixtures/anidb/frieren_s02_contract.xml").read_bytes()


class SeasonTwoAniList:
    async def search(self, query):
        return AniListLookup(ProviderStatus.OK, query, candidates=[
            AniListCandidate(
                182255,
                (ExternalId("anilist", "182255"), ExternalId("mal", "59978")),
                AniListTitle(romaji="Sousou no Frieren 2nd Season",
                             english="Frieren: Beyond Journey's End Season 2"),
                format="TV", season_year=2026, episodes=10,
            ),
        ])


class SeasonTwoTsukiHime(FakeProvider):
    async def resolve_anime_identity(self, anilist_id, mal_id):
        assert (anilist_id, mal_id) == (182255, 59978)
        return TsukiHimeAnimeIdentity(284, 182255, 59978, 18886)


class SeasonTwoAniDB:
    async def get_anime_for_candidate(self, candidate, anidb_id):
        assert candidate.anilist_id == 182255
        assert anidb_id == 18886
        anime = parse_anime_xml(FRIEREN_S02_XML)
        mapping = map_from_anidb_xml(candidate, FRIEREN_S02_XML)
        return AniDBLookup(ProviderStatus.OK, anidb_id, anime=anime, mapping=mapping)


def test_search_connects_exact_tsukihime_anidb_crosswalk_to_live_batch_episode_resolver():
    files = [FileEntry(f"[Group] Sousou no Frieren - {28 + ep} (S02E{ep:02d}).mkv", 100)
             for ep in range(1, 11)]
    files.insert(0, FileEntry("[Group] OP3.mkv", 20))
    batch = Release(
        "nekobt", "[Group] Sousou no Frieren S02 Blu-ray batch", 1020,
        release_kind=ReleaseKind.BLURAY, season_number=None, episode_type=EpisodeType.TV,
        is_batch=True, files=files,
        external_ids={"raw": {"anilist_id": 182255}},
    )
    nekobt = FakeProvider("nekobt", [batch])
    tsukihime = SeasonTwoTsukiHime("tsukihime", [])
    app = create_app(provider_bundle={
        "anilist": SeasonTwoAniList(), "nekobt": nekobt, "tsukihime": tsukihime,
        "seadex": FakeSeaDex(), "anidb": SeasonTwoAniDB(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Sousou no Frieren 2nd Season",
        "selected_anilist_id": 182255, "season_number": 2,
    })
    assert response.status_code == 200, response.text
    assert batch.season_number is None
    assert batch.effective_season_number == 2
    assert any(item["title"] == batch.title for item in response.json()["report"]["bluray_batches"])
    assert [item.episode_number for item in batch.files[1:]] == list(range(1, 11))
    assert all(item.season_number == 2 and item.confidence == 1.0 for item in batch.files[1:])
    assert batch.files[0].episode_number is None
    assert batch.external_ids["episode_resolution_outcomes"][0]["status"] == "NON_EPISODE_EXTRA"
    assert sum(item["status"] == "RESOLVED" for item in batch.external_ids["episode_resolution_outcomes"]) == 10
    statuses = {item["provider"]: item for item in response.json()["provider_status"]}
    assert statuses["anidb"]["status"] == "OK"
    assert "10 batch files" in statuses["anidb"]["warnings"][-1]

def test_search_resolves_title_without_batch_keyword_and_returns_file_outcomes():
    from anime_picker.providers.normalization import normalize_release

    files = [
        {
            "path": f"Sousou no Frieren 2nd Season - {episode:02d} (BD 1080p HEVC Opus).mkv",
            "length": 100,
        }
        for episode in range(1, 11)
    ]
    batch = normalize_release("nekobt", {
        "id": "kikuri-live-fixture",
        "title": "[kikuri] Sousou no Frieren 2nd Season (BD 1080p HEVC Opus)",
        "size": 1000,
        "files": files,
        "anilist_id": 182255,
    })
    assert batch is not None
    assert batch.is_batch is True

    nekobt = FakeProvider("nekobt", [batch])
    tsukihime = SeasonTwoTsukiHime("tsukihime", [])
    app = create_app(provider_bundle={
        "anilist": SeasonTwoAniList(), "nekobt": nekobt, "tsukihime": tsukihime,
        "seadex": FakeSeaDex(), "anidb": SeasonTwoAniDB(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Sousou no Frieren 2nd Season",
        "selected_anilist_id": 182255, "season_number": 2,
    })

    assert response.status_code == 200, response.text
    ranked = response.json()["report"]["best_overall"]
    assert ranked
    result = next(item for item in ranked if "kikuri" in item["title"].casefold())
    outcomes = result["provider_ids"]["episode_resolution_outcomes"]
    assert [item["status"] for item in outcomes] == ["RESOLVED"] * 10
    assert [item["episode"] for item in outcomes] == list(range(1, 11))
    assert [item["episode"] for item in result["files"]] == list(range(1, 11))



def test_search_resolves_identity_verified_nekobt_single_episode_with_anidb_metadata():
    release = Release(
        "nekobt", "[Group] Sousou no Frieren S02E01 1080p WEB-DL",
        900_000_000, release_kind=ReleaseKind.WEB, season_number=2,
        episode_type=EpisodeType.TV, episodes=[1], seeders=25,
        external_ids={"raw": {"anilist_id": 182255, "media_id": "media-182255"}},
    )
    nekobt = FakeProvider("nekobt", [release])
    tsukihime = SeasonTwoTsukiHime("tsukihime", [])
    app = create_app(provider_bundle={
        "anilist": SeasonTwoAniList(), "nekobt": nekobt, "tsukihime": tsukihime,
        "seadex": FakeSeaDex(), "anidb": SeasonTwoAniDB(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Sousou no Frieren 2nd Season",
        "selected_anilist_id": 182255, "season_number": 2,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    ranked = payload["report"]["best_overall"]
    assert len(ranked) == 1
    assert ranked[0]["provider"] == "nekobt"
    assert ranked[0]["resolved_episode_keys"] == [{
        "anime_identity": "anilist:182255", "season": 2,
        "episode_type": "TV", "episode": 1, "absolute_number": None,
    }]
    assert ranked[0]["provider_ids"]["episode_resolution"]["1"]["confidence"] == 1.0
    statuses = {item["provider"]: item for item in payload["provider_status"]}
    assert statuses["anidb"]["status"] == "OK"
    assert "1 exact-ID single releases" in statuses["anidb"]["warnings"][-1]


def test_search_does_not_bind_single_release_from_conflicting_season():
    release = Release(
        "nekobt", "[Group] Sousou no Frieren S01E01 1080p WEB-DL",
        900_000_000, release_kind=ReleaseKind.WEB, season_number=1,
        episode_type=EpisodeType.TV, episodes=[1],
        external_ids={"raw": {"anilist_id": 182255, "media_id": "media-182255"}},
    )
    nekobt = FakeProvider("nekobt", [release])
    app = create_app(provider_bundle={
        "anilist": SeasonTwoAniList(), "nekobt": nekobt,
        "tsukihime": SeasonTwoTsukiHime("tsukihime", []),
        "seadex": FakeSeaDex(), "anidb": SeasonTwoAniDB(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Sousou no Frieren 2nd Season",
        "selected_anilist_id": 182255, "season_number": 2,
    })
    assert response.status_code == 200, response.text
    assert release.resolved_episode_keys == []
    assert release.season_number == 1


def test_anirena_exact_anilist_id_verifies_identity_but_not_missing_episode_manifest():
    matching = Release(
        "anirena", "Sousou no Frieren - S02 [BD.1080p.AV1]", 0,
        release_kind=ReleaseKind.BLURAY, season_number=2,
        external_ids={"raw": {"anilist_id": 182255}},
    )
    conflicting = Release(
        "anirena", "Sousou no Frieren - S02 [BD.1080p.AV1] (conflicting ID)", 0,
        release_kind=ReleaseKind.BLURAY, season_number=2,
        external_ids={"raw": {"anilist_id": 101}},
    )
    anirena = FakeProvider("anirena", [matching, conflicting])
    app = create_app(provider_bundle={
        "anilist": SeasonTwoAniList(),
        "nekobt": FakeProvider("nekobt", []),
        "tsukihime": SeasonTwoTsukiHime("tsukihime", []),
        "anirena": anirena,
        "seadex": FakeSeaDex(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Sousou no Frieren 2nd Season",
        "selected_anilist_id": 182255, "season_number": 2,
    })
    assert response.status_code == 200, response.text
    rows = {item["title"]: item for item in response.json()["unverified_releases"]}
    exact = rows[matching.title]
    mismatch = rows[conflicting.title]
    assert exact["identity_verified"] is True
    assert exact["identity_verification_reason"] == "Exact AniList ID matches the selected anime."
    assert exact["episode_verification_reason"] == (
        "No episode number or file manifest was supplied by AniRena."
    )
    assert mismatch["identity_verified"] is False
    assert mismatch["identity_verification_reason"] == (
        "AniList ID in provider metadata does not match the selected anime."
    )
    assert not response.json()["report"]["best_overall"]


def test_anirena_exact_mal_crosswalk_verifies_identity_without_inventing_episode_evidence():
    release = Release(
        "anirena", "Sousou no Frieren S02E01 [1080p WEB]", 900_000_000,
        release_kind=ReleaseKind.WEB, season_number=2, episodes=[],
        external_ids={"raw": {"mal_id": 59978}},
    )
    app = create_app(provider_bundle={
        "anilist": SeasonTwoAniList(),
        "nekobt": FakeProvider("nekobt", []),
        "tsukihime": SeasonTwoTsukiHime("tsukihime", []),
        "anirena": FakeProvider("anirena", [release]),
        "seadex": FakeSeaDex(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Sousou no Frieren 2nd Season",
        "selected_anilist_id": 182255, "season_number": 2,
    })
    assert response.status_code == 200, response.text
    row = next(item for item in response.json()["unverified_releases"]
               if item["provider"] == "anirena")
    assert row["identity_verified"] is True
    assert row["identity_verification_reason"] == (
        "Exact AniRena MAL ID matches the selected anime's MAL crosswalk."
    )
    assert row["episode_verification_reason"] == (
        "No episode number or file manifest was supplied by AniRena."
    )
    assert response.json()["report"]["best_overall"] == []

def test_name_browser_returns_all_candidates_sorted_by_title_without_promoting_identity():
    releases = []
    for index in range(60):
        provider = "nekobt" if index == 0 else "tsukihime"
        metadata = {"raw": {"anilist_id": 101}} if index < 5 else {"raw": {}}
        releases.append(Release(
            provider,
            f"Release {59 - index:02d} [Group] WEB-DL",
            1000 + index,
            release_kind=ReleaseKind.WEB,
            season_number=1,
            episode_type=EpisodeType.TV,
            episodes=[1],
            info_hash=f"{index + 1:040x}",
            external_ids=metadata,
        ))
    client, _, _ = make_client(releases)
    response = client.post("/api/search", json={
        "query": "Example Anime",
        "selected_anilist_id": 101,
        "season_number": 1,
        "limit": 100,
    })
    assert response.status_code == 200, response.text
    payload = response.json()
    rows = payload["name_sorted_releases"]
    assert payload["name_sorted_count"] == 60
    assert len(rows) == 60
    assert len(payload["unverified_releases"]) == 50
    assert payload["unverified_count"] == 55
    titles = [item["title"] for item in rows]
    assert titles == sorted(titles, key=str.casefold)
    assert sum(item["identity_verified"] for item in rows) == 5
    assert sum(item["verification_status"] == "IDENTITY_UNVERIFIED" for item in rows) == 55
    assert all(item["provider"] and item["page_url"] == "" for item in rows)
    # The strict ranking remains limited to the five exact-ID candidates.
    assert payload["report"]["diagnostics"]["eligible_candidates"] == 5


def test_name_browser_page_and_script_are_served():
    client, _, _ = make_client()
    page = client.get("/names")
    script = client.get("/static/names.js")
    assert page.status_code == 200
    assert "Browse releases by name" in page.text
    assert 'src="/static/names.js" defer' in page.text
    assert script.status_code == 200
    assert "name_sorted_releases" in script.text



def test_names_browser_does_not_promote_partial_batches_and_ignores_non_episode_extras():
    partial = Release(
        "nekobt", "Example Anime S01 Batch partial [BD 1080p]", 900_000_000,
        release_kind=ReleaseKind.BLURAY, season_number=1, is_batch=True,
        files=[
            FileEntry("Example Anime S01E01.mkv", 400_000_000),
            FileEntry("Example Anime S01E02.mkv", 400_000_000),
            FileEntry("OP3.mkv", 100_000_000),
        ],
        external_ids={
            "raw": {"anilist_id": 101},
            "episode_resolution_outcomes": [
                {"file_index": 0, "status": "RESOLVED", "episode": 1},
                {"file_index": 1, "status": "UNRESOLVED"},
                {"file_index": 2, "status": "NON_EPISODE_EXTRA"},
            ],
        },
    )
    complete = Release(
        "nekobt", "Example Anime S01 Batch complete [BD 1080p]", 900_000_000,
        release_kind=ReleaseKind.BLURAY, season_number=1, is_batch=True,
        files=[
            FileEntry("Example Anime S01E01.mkv", 400_000_000),
            FileEntry("Example Anime S01E02.mkv", 400_000_000),
            FileEntry("OP3.mkv", 100_000_000),
        ],
        external_ids={
            "raw": {"anilist_id": 101},
            "episode_resolution_outcomes": [
                {"file_index": 0, "status": "RESOLVED", "episode": 1},
                {"file_index": 1, "status": "RESOLVED", "episode": 2},
                {"file_index": 2, "status": "NON_EPISODE_EXTRA"},
            ],
        },
    )
    app = create_app(provider_bundle={
        "anilist": FakeAniList(),
        "nekobt": FakeProvider("nekobt", [partial, complete]),
        "tsukihime": FakeProvider("tsukihime", []),
        "seadex": FakeSeaDex(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Example Anime", "selected_anilist_id": 101, "season_number": 1,
    })
    assert response.status_code == 200, response.text
    rows = {item["title"]: item for item in response.json()["name_sorted_releases"]}

    partial_row = rows[partial.title]
    assert partial_row["identity_verified"] is True
    assert partial_row["episode_verified"] is False
    assert partial_row["verification_status"] == "IDENTITY_VERIFIED_BATCH_PARTIAL"
    assert partial_row["episode_verification_reason"] == (
        "Resolved 1 of 2 batch episodes (1 non-episode extra ignored)."
    )

    complete_row = rows[complete.title]
    assert complete_row["identity_verified"] is True
    assert complete_row["episode_verified"] is True
    assert complete_row["verification_status"] == "IDENTITY_AND_EPISODE_VERIFIED"
    assert complete_row["episode_verification_reason"] == (
        "All 2 batch episodes resolved (1 non-episode extra ignored)."
    )


def test_names_browser_reports_exact_anirena_mal_crosswalk_reason():
    release = Release(
        "anirena", "Example Anime S01E01 [1080p WEB]", 0,
        release_kind=ReleaseKind.WEB, season_number=1,
        external_ids={"raw": {"mal_id": 59978}},
    )
    class AniListWithMal:
        async def search(self, query):
            return AniListLookup(ProviderStatus.OK, query, candidates=[
                AniListCandidate(
                    101,
                    (ExternalId("anilist", "101"), ExternalId("mal", "59978")),
                    AniListTitle(romaji="Example Anime", english="Example Anime"),
                    format="TV", season_year=2024, episodes=12,
                ),
            ])
    app = create_app(provider_bundle={
        "anilist": AniListWithMal(),
        "nekobt": FakeProvider("nekobt", []),
        "tsukihime": FakeProvider("tsukihime", []),
        "anirena": FakeProvider("anirena", [release]),
        "seadex": FakeSeaDex(),
    })
    response = TestClient(app, base_url="http://localhost").post("/api/search", json={
        "query": "Example Anime", "selected_anilist_id": 101, "season_number": 1,
    })
    assert response.status_code == 200, response.text
    row = next(item for item in response.json()["name_sorted_releases"]
               if item["provider"] == "anirena")
    assert row["identity_verified"] is True
    assert row["verification_status"] == "IDENTITY_VERIFIED_EPISODE_UNRESOLVED"
    assert row["identity_verification_reason"] == (
        "Exact AniRena MAL ID matches the selected anime's MAL crosswalk."
    )
