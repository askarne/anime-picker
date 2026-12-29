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
    assert "createObjectURL" in script.text
    assert "localStorage" not in script.text
    assert "fetch(" not in script.text
    assert "Content-Security-Policy" in page.headers
    assert "unsafe-inline" not in page.headers["content-security-policy"]


def test_search_page_links_to_provider_settings():
    app = create_app(provider_bundle={})
    response = TestClient(app).get("/")
    assert response.status_code == 200
    assert 'href="/settings"' in response.text
