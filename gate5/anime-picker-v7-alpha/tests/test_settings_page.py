from fastapi.testclient import TestClient

from anime_picker.api import create_app


def test_provider_settings_page_and_assets_are_served_without_inline_script():
    app = create_app(provider_bundle={})
    client = TestClient(app, base_url="http://localhost")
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
    response = TestClient(app, base_url="http://localhost").get("/")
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
    response = TestClient(app, base_url="http://localhost").post("/api/providers/test", json={"query": "Frieren"})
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
    response = TestClient(app, base_url="http://localhost").post("/api/providers/test", json={"query": "x"})
    assert response.status_code == 422


def test_first_start_creates_real_multiline_env_with_private_permissions(tmp_path, monkeypatch):
    import anime_picker.api as api_module

    env_path = tmp_path / ".env"
    monkeypatch.setattr(api_module, "ENV_PATH", env_path)
    monkeypatch.setattr(api_module, "PROJECT_ROOT", tmp_path)
    api_module._ensure_local_env()

    content = env_path.read_text(encoding="utf-8")
    assert content.count("\\n") == 0
    assert 'ANIDB_CLIENT_NAME="animepickerhttp"\n' in content
    assert 'ANIDB_CLIENT_VERSION="1"\n' in content
    assert len(content.splitlines()) >= 7
    assert env_path.stat().st_mode & 0o777 == 0o600


def test_settings_api_updates_existing_env_keys_without_duplicates(tmp_path, monkeypatch):
    import anime_picker.api as api_module

    env_path = tmp_path / ".env"
    env_path.write_text('NEKOBT_API_KEY="old-secret"\nANIME_PICKER_RATE_LIMIT="60"\n',
                        encoding="utf-8")
    monkeypatch.setattr(api_module, "ENV_PATH", env_path)
    monkeypatch.setattr(api_module, "PROJECT_ROOT", tmp_path)
    client = TestClient(create_app(provider_bundle={}), base_url="http://localhost")
    response = client.post("/api/settings", json={"values": {
        "NEKOBT_API_KEY": "new-secret",
        "ANIME_PICKER_RATE_LIMIT": "75",
        "JIKAN_EPISODE_METADATA": "1",
    }}, headers={"Origin": "http://localhost"})
    assert response.status_code == 200
    content = env_path.read_text(encoding="utf-8")
    assert content.count("\\n") == 0
    assert content.count("NEKOBT_API_KEY=") == 1
    assert 'NEKOBT_API_KEY="new-secret"' in content
    assert 'ANIME_PICKER_RATE_LIMIT="75"' in content
    assert 'JIKAN_EPISODE_METADATA="1"' in content
    assert env_path.stat().st_mode & 0o777 == 0o600


def test_settings_api_rejects_cross_origin_and_unknown_keys(tmp_path, monkeypatch):
    import anime_picker.api as api_module

    env_path = tmp_path / ".env"
    env_path.write_text("", encoding="utf-8")
    monkeypatch.setattr(api_module, "ENV_PATH", env_path)
    monkeypatch.setattr(api_module, "PROJECT_ROOT", tmp_path)
    client = TestClient(create_app(provider_bundle={}), base_url="http://localhost")
    cross_origin = client.post("/api/settings", json={"values": {}},
        headers={"Origin": "http://attacker.example"})
    unknown = client.post("/api/settings", json={"values": {"EXTRA_SECRET": "x"}},
        headers={"Origin": "http://localhost"})
    assert cross_origin.status_code == 403
    assert unknown.status_code == 400
