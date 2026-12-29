from fastapi.testclient import TestClient

from anime_picker.api import create_app


def test_provider_settings_page_and_assets_are_served_without_inline_script():
    app = create_app(provider_bundle={})
    client = TestClient(app)
    page = client.get("/settings")
    script = client.get("/static/settings.js")

    assert page.status_code == 200
    assert "Provider Settings" in page.text
    assert 'src="/static/settings.js" defer' in page.text
    assert script.status_code == 200
    assert "fetch('/api/settings'" in script.text
    assert "localStorage" not in script.text
    assert "fetch('/api/providers/test'" in script.text
    assert "Content-Security-Policy" in page.headers
    assert "unsafe-inline" not in page.headers["content-security-policy"]


def test_search_page_links_to_provider_settings():
    app = create_app(provider_bundle={})
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert 'href="/settings"' in response.text


from types import SimpleNamespace

from anime_picker.domain import ProviderStatus


class _ProbeProvider:
    async def search(self, query, *, limit=1):
        assert query == "Frieren"
        assert limit == 1
        return SimpleNamespace(status=ProviderStatus.OK, items=[object()], error=None)


class _NeedsAnimeId:
    pass


def test_provider_test_endpoint_reports_live_results_and_skipped_sources():
    app = create_app(provider_bundle={
        "anilist": _ProbeProvider(),
        "nekobt": _ProbeProvider(),
        "anidb": _NeedsAnimeId(),
    })
    response = TestClient(app).post("/api/providers/test", json={"query": "Frieren"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["connected"] == 2
    assert payload["tested"] == 2
    assert {item["provider"]: item["status"] for item in payload["results"]} == {
        "anilist": "CONNECTED",
        "nekobt": "CONNECTED",
        "anidb": "SKIPPED",
    }


def test_provider_test_endpoint_rejects_too_short_query():
    app = create_app(provider_bundle={"anilist": _ProbeProvider()})
    response = TestClient(app).post("/api/providers/test", json={"query": "x"})
    assert response.status_code == 422
