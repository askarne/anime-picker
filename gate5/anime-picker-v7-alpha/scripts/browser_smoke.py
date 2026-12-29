from __future__ import annotations

import time
from threading import Thread
from urllib.request import urlopen

import uvicorn
from playwright.sync_api import sync_playwright

from anime_picker.api import create_app
from anime_picker.domain import ExternalId, ProviderResult, ProviderStatus
from anime_picker.providers.anilist import AniListCandidate, AniListLookup, AniListTitle
from anime_picker.providers.seadex import SeaDexLookup


class FakeAniList:
    async def search(self, query):
        return AniListLookup(ProviderStatus.OK, query, candidates=[
            AniListCandidate(
                101,
                (ExternalId("anilist", "101"),),
                AniListTitle(
                    romaji="Example Anime 2nd Season",
                    english="Example Anime 2nd Season",
                    user_preferred='<img src=x onerror="window.__xss=1">',
                ),
                format="TV",
                season_year=2024,
                episodes=12,
            ),
        ])


class FakeProvider:
    def __init__(self, name):
        self.name = name

    async def search(self, query, **options):
        return ProviderResult(self.name, ProviderStatus.EMPTY, items=[])


class FakeSeaDex:
    async def lookup(self, anilist_id):
        return SeaDexLookup(ProviderStatus.EMPTY, anilist_id)


def main() -> None:
    app = create_app(provider_bundle={
        "anilist": FakeAniList(),
        "nekobt": FakeProvider("nekobt"),
        "tsukihime": FakeProvider("tsukihime"),
        "seadex": FakeSeaDex(),
    })
    server = uvicorn.Server(uvicorn.Config(
        app,
        host="127.0.0.1",
        port=8765,
        log_level="error",
        lifespan="on",
    ))
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            try:
                with urlopen("http://127.0.0.1:8765/healthz", timeout=1) as response:
                    if response.status == 200:
                        break
            except Exception:
                time.sleep(0.1)
        else:
            raise RuntimeError("FastAPI test server did not start")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            response = page.goto("http://127.0.0.1:8765/", wait_until="networkidle")
            assert response is not None and response.status == 200
            assert "default-src 'self'" in response.headers.get("content-security-policy", "")
            page.locator("#query").fill("Example Anime")
            page.get_by_role("button", name="Find candidates").click()
            page.get_by_role("button", name="Select").wait_for()
            assert '<img src=x onerror="window.__xss=1">' in page.locator("#candidates").inner_text()
            assert page.locator("#candidates img").count() == 0
            assert page.evaluate("window.__xss === undefined")
            page.get_by_role("button", name="Select").click()
            assert page.locator("#search-panel").is_visible()
            assert page.locator("#season").input_value() == "2"
            assert "Season 2 detected" in page.locator("#note").inner_text()
            page.get_by_role("button", name="Search providers").click()
            page.locator("#results").wait_for(state="visible", timeout=5000)
            assert page.locator("#results").is_visible()
            assert "Best overall (0)" in page.locator("#ranked").inner_text()
            assert not page_errors, page_errors
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    print("PASS browser E2E: FastAPI + fake provider adapters, explicit identity selection, search, CSP, and XSS-safe DOM")


if __name__ == "__main__":
    main()
