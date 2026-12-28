from __future__ import annotations

import json
from playwright.sync_api import sync_playwright

CANDIDATES = {
    "status": "AMBIGUOUS",
    "recommended_anilist_id": None,
    "candidates": [{
        "anilist_id": 101,
        "title": {
            "romaji": "Example Anime",
            "english": "Example Anime",
            "native": None,
            "user_preferred": '<img src=x onerror="window.__xss=1">',
        },
        "format": "TV",
        "season_year": 2024,
        "episodes": 12,
        "score": 0.5,
        "reasons": ["title similarity"],
    }],
    "warnings": [],
}

SEARCH_RESULT = {
    "identity": {"identity_key": "anilist:101", "anilist_id": 101, "title": {}, "confirmed_by": "user"},
    "report": {"diagnostics": {"input_candidates": 0, "eligible_candidates": 0}, "best_overall": []},
    "unverified_releases": [],
    "provider_status": [],
    "warnings": [],
}


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        calls: list[tuple[str, dict]] = []

        def mock_api(route):
            request = route.request
            payload = json.loads(request.post_data or "{}")
            calls.append((request.url, payload))
            if request.url.endswith("/api/meta/candidates"):
                route.fulfill(status=200, content_type="application/json", body=json.dumps(CANDIDATES))
            elif request.url.endswith("/api/search"):
                route.fulfill(status=200, content_type="application/json", body=json.dumps(SEARCH_RESULT))
            else:
                route.fulfill(status=404, body="not found")

        page.route("**/api/**", mock_api)
        page.goto("http://127.0.0.1:8765/static/", wait_until="domcontentloaded")
        page.locator("#query").fill("Example Anime")
        page.get_by_role("button", name="Find candidates").click()
        page.get_by_role("button", name="Select").wait_for()
        assert '<img src=x onerror="window.__xss=1">' in page.locator("#candidates").inner_text()
        assert page.locator("#candidates img").count() == 0
        assert page.evaluate("window.__xss === undefined")
        page.get_by_role("button", name="Select").click()
        assert page.locator("#search-panel").is_visible()
        page.get_by_role("button", name="Search providers").click()
        page.locator("#results").wait_for(state="visible", timeout=5000)
        assert page.locator("#results").is_visible()
        assert "Best overall (0)" in page.locator("#ranked").inner_text()
        assert [url.rsplit("/", 1)[-1] for url, _ in calls] == ["candidates", "search"]
        assert calls[1][1]["selected_anilist_id"] == 101
        browser.close()
    print("PASS browser smoke: candidate search, explicit selection, search submission, safe text rendering")


if __name__ == "__main__":
    main()
