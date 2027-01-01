from __future__ import annotations

import time
from threading import Thread
from urllib.request import urlopen

import uvicorn
from playwright.sync_api import sync_playwright

from anime_picker.api import app


def main() -> None:
    server = uvicorn.Server(uvicorn.Config(
        app,
        host="127.0.0.1",
        port=8766,
        log_level="error",
        lifespan="on",
    ))
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(150):
            try:
                with urlopen("http://127.0.0.1:8766/healthz", timeout=1) as response:
                    if response.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            raise RuntimeError("Live FastAPI server did not start")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_default_timeout(30_000)
            page_errors: list[str] = []
            api_responses: list[str] = []
            search_requests: list[str] = []
            search_finished: list[str] = []
            request_failures: list[str] = []
            page.on("request", lambda request: search_requests.append(request.url)
                    if "/api/search" in request.url else None)
            page.on("requestfinished", lambda request: search_finished.append(request.url)
                    if "/api/search" in request.url else None)
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.on("response", lambda response: api_responses.append(
                f"{response.status} {response.url}") if "/api/search" in response.url else None)
            page.on("requestfailed", lambda request: request_failures.append(
                f"{request.url}: {request.failure}"))
            response = page.goto("http://127.0.0.1:8766/", wait_until="networkidle")
            assert response is not None and response.status == 200
            page.locator("#query").fill("Frieren")
            page.get_by_role("button", name="Find candidates").click()
            page.get_by_role("button", name="Select").first.wait_for(timeout=30_000)
            page.get_by_role("button", name="Select").first.click()
            page.get_by_role("button", name="Search providers").click()
            try:
                # Provider orchestration allows 90 seconds, plus metadata lookups.
                page.locator("#results").wait_for(state="visible", timeout=180_000)
            except Exception:
                print("Live search requests:", search_requests)
                print("Live search finished:", search_finished)
                print("Live search API responses:", api_responses)
                print("Live search request failures:", request_failures)
                print("Live search UI error:", page.locator("#search-error").inner_text())
                print("Live search page errors:", page_errors)
                raise
            page.wait_for_function(
                "() => document.querySelector('#statuses')?.innerText.includes('nekobt') "
                "&& document.querySelector('#statuses')?.innerText.includes('tsukihime')",
                timeout=30_000,
            )
            status_text = page.locator("#statuses").inner_text()
            assert "nekobt" in status_text.lower()
            assert "tsukihime" in status_text.lower()
            assert "magnet:" not in page.locator("body").inner_text().lower()
            assert not page_errors, page_errors
            print("PASS live browser E2E: AniList candidate selection + real NekoBT/TsukiHime/SeaDex API orchestration")
            print("Provider status summary:")
            print(status_text)
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=8)


if __name__ == "__main__":
    main()
