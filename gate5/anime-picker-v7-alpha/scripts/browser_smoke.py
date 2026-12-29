from __future__ import annotations

import json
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
            page.route("**/api/search", lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "provider_status": [{"provider": "nekobt", "status": "OK", "received": 1}],
                    "report": {
                        "diagnostics": {"input_candidates": 1, "eligible_candidates": 1},
                        "episode_choices": [{
                            "season": 1, "episode_type": "TV", "episode": 1,
                            "release_kind": "WEB",
                            "smallest": {
                                "title": "[Group] Example S01E01 1080p",
                                "provider": "nekobt",
                                "page_url": "https://source.example/releases/123",
                                "source_urls": ["https://source.example/releases/123"],
                                "torrent_file_url": "https://source.example/download/123.torrent",
                                "magnet": "magnet:?xt=urn:btih:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                                "size_bytes": 123456,
                                "file_path": "Example S01E01.mkv",
                                "is_batch": True,
                                "resolution": 1080,
                            },
                            "alternatives": [],
                        }],
                        "bluray_batches": [],
                        "best_overall": [],
                        "warnings": [],
                    },
                    "unverified_releases": [],
                    "unverified_count": 0,
                    "warnings": [],
                }),
            ))
            page.get_by_role("button", name="Search providers").click()
            page.locator("#results").wait_for(state="visible", timeout=5000)
            assert page.locator("#results").is_visible()
            file_link = page.locator("a.file-source-link")
            assert file_link.count() >= 1
            assert file_link.first.inner_text() == "Example S01E01.mkv"
            assert file_link.first.get_attribute("href") == "https://source.example/releases/123"
            assert file_link.first.get_attribute("target") == "_blank"
            torrent_link = page.get_by_role("link", name="Download torrent")
            assert torrent_link.count() >= 1
            assert torrent_link.first.get_attribute("href") == "https://source.example/download/123.torrent"
            assert page.get_by_role("button", name="Copy magnet").count() >= 1
            assert not page_errors, page_errors
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    print("PASS browser E2E: FastAPI + fake provider adapters, explicit identity selection, search, CSP, and XSS-safe DOM")


if __name__ == "__main__":
    main()
