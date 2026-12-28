# Gate 7 — UI & Integration Specification

**State:** implementation started; acceptance is not complete.  
**Branch:** \`gate7/ui-integration\`  
**Base:** Gate 6 accepted head \`c260bc1741975f6732bbfb8e131cbba49f5aaf3a\`.

## Implemented vertical slice

- FastAPI app factory and ASGI entry point: \`uvicorn anime_picker.main:app\`.
- Health and last-known provider status endpoints.
- AniList candidate search with confidence and reason output; no automatic identity selection.
- Search requires explicit candidate selection and revalidates the AniList ID against fresh results.
- NekoBT and TsukiHime search through \`SearchOrchestrator\`; optional NekoBT session cookie is server-side only through \`NEKOBT_SSID\`.
- SeaDex lookup is scoped to the selected AniList ID; enrichment uses exact BTIH matching.
- Browser UI presents candidates, season filtering, ranking, unverified matches, and provider diagnostics.
- A release enters ranking only when raw provider metadata contains an explicit matching AniList ID. Generic provider IDs and title similarity are insufficient.
- API responses omit magnet URIs and raw provider payloads.

## Acceptance matrix

| ID | Requirement | Status |
|---|---|---|
| G7-01 | FastAPI app and health endpoint | PASS CI #468 |
| G7-02 | Candidate alternatives/reasons, no auto-confirm | PASS CI #468 |
| G7-03 | Search requires fresh, user-selected AniList candidate | PASS CI #468 |
| G7-04 | Exact-ID release binding; no generic-ID/title-only binding | PASS CI #468 |
| G7-05 | Shared orchestrator and provider option isolation | PASS CI #468 |
| G7-06 | AniList-scoped SeaDex and exact-BTIH enrichment | PASS CI #468; exact-BTIH API integration test |
| G7-07 | Safe DOM text rendering, no inline event handlers | PASS CI #468 — Chromium XSS probe, CSP, actual FastAPI HTTP flow; manual cross-browser review pending |
| G7-08 | Per-provider status and partial-failure visibility | PASS CI #468 |
| G7-09 | No magnets, raw payloads, or credentials in public responses | PASS CI #468 |
| G7-10 | Bounded input validation | PASS CI #468 |
| G7-11 | Live UI/API and browser smoke | PASS CI #485/#486 — deterministic browser regression plus live Chromium journey through FastAPI and real upstream adapters |
| G7-12 | Deployment documentation and security review | Local run/deployment notes updated; production security review pending |

## Deliberate limitations

- Provider results without explicit AniList ID metadata are displayed as unverified and excluded from ranking.
- This is a stateless thin web client, not a persisted account/session system.
- Identity selection is revalidated for every search.
- The UI does not expose magnet links or download actions.
- Search is limited to NekoBT and TsukiHime; new providers require their own contract review.

## Remaining work

1. Run the complete Python 3.14.10 suite plus API tests.
2. Fix integration defects found by CI.
3. Verify browser interaction and add a browser smoke where supported.
4. Add launch/configuration/deployment guidance.
5. Review CORS, host binding, rate limiting, and security headers before production.
6. Record actual CI evidence in \`IMPLEMENTATION_STATUS.md\` and \`PROCESS.txt\`; do not close Gate 7 until every acceptance row passes.


## CI checkpoint — first Gate 7 vertical slice

- Run #372: https://github.com/askarne/anime-picker/actions/runs/52252056102
- Python 3.14.10 regression: **180 passed in 0.97s**.
- All four jobs passed: regression, live provider smoke, official AniDB crosswalk, and live Gate 5 EpisodeResolver manifest integration.
- Live resolver remains NekoBT S02 10/10, TsukiHime S01 28/28, TsukiHime S02 10/10; OP3/ED3 remain extras.
- Follow-up changes add homepage delivery verification, AniList rate-limit handling, package-data inclusion, and a non-fixed season selector. Their CI runs #375/#378 are pending at this checkpoint.
- Gate 7 remains in progress; browser interaction and production security review are not yet accepted.


## CI checkpoint — Gate 7 API/UI integration

- Push run #383: https://github.com/askarne/anime-picker/actions/runs/52252608876 — all four jobs passed.
- Push run #384: https://github.com/askarne/anime-picker/actions/runs/52252615622 — all four jobs passed.
- Run #384 regression: Python 3.14.10, **184 tests passed in 0.831s**, zero failures and zero errors (JUnit artifact verified).
- Both runs passed live provider smoke, official AniDB crosswalk, and live manifest EpisodeResolver integration.
- Live resolver evidence: NekoBT S02 10/10 with OP3/ED3 extras; TsukiHime S01 28/28; TsukiHime S02 10/10.
- API coverage includes exact AniList identity gating, explicit candidate confirmation, unverified-result isolation, provider failure/rate-limit handling, exact-BTIH SeaDex enrichment, no magnet output, homepage serving, and baseline security headers.
- Gate 7 remains **IN PROGRESS** because a real browser/manual interaction pass, browser automation, request rate limiting, CSP, and production deployment hardening remain open.


## CI checkpoint — API rate limiting

- Added a per-socket-peer-IP fixed-window limiter for `/api/*` routes, defaulting to 60 requests per 60 seconds.
- Supports `ANIME_PICKER_RATE_LIMIT` and `ANIME_PICKER_RATE_WINDOW_SECONDS`; returns HTTP 429 and `Retry-After` plus rate-limit headers.
- Health endpoint is excluded. Forwarded headers are not trusted. The limiter is process-local and does not replace reverse-proxy/distributed limits.
- Added a deterministic API test that verifies allowed requests, quota headers, 429, and health endpoint exclusion.
- CSP remains deliberately pending because the current static UI has inline style/script assets; deploy notes specify externalization or nonce/hash policy before production.
- Code and docs have been pushed; CI for the resulting branch head is required before marking this acceptance item PASS.


## Browser automation checkpoint

- Added `scripts/browser_smoke.py` using Playwright Chromium.
- Exercises candidate lookup UI, explicit candidate selection, search submission, result rendering, and safe text rendering through real FastAPI HTTP endpoints using deterministic fake provider adapters.
- Includes an XSS regression probe: an HTML-looking candidate title must remain text and must not create an image element or execute an event handler.
- Added a dedicated `browser-smoke` GitHub Actions job that installs Chromium and runs the script against the served static UI.
- This is a real browser interaction test but uses deterministic fake provider adapters; it does not verify live upstream provider connectivity or replace manual cross-browser review. CI is pending.


## Browser automation CI verification — 2026-12-28

- Push Run #408: all five jobs SUCCESS. Python 3.14.10 regression: **185 passed in 1.08s** (27 warnings). Playwright Chromium browser smoke PASS. Live provider smoke PASS, official AniDB crosswalk PASS, live EpisodeResolver manifest integration PASS (3/3).
- PR Run #409: all five jobs SUCCESS, including the same Playwright browser smoke, regression, live provider, AniDB, and manifest-resolution jobs.
- Browser smoke confirms candidate discovery, explicit selection, search submission, result rendering, and XSS-safe text rendering in Chromium. The browser test exercises real FastAPI endpoints with fake adapters; live upstream provider connectivity and manual browser review remain outstanding.
- Gate 7 remains IN PROGRESS. G7-11 is partial, not complete; G7-12 production security review remains open.


## CSP hardening checkpoint — 2026-12-28 (CI pending)

- Extracted inline CSS and JavaScript into `static/app.css` and `static/app.js`; the HTML now references same-origin static assets.
- FastAPI adds a restrictive same-origin Content-Security-Policy without `unsafe-inline` or `unsafe-eval`.
- Added API tests verifying the external assets are served and the CSP directives are present; browser smoke now serves the package static mount and exercises the externalized UI.
- This addresses the application-level CSP gap. Production reverse-proxy/header precedence, host allowlisting, trusted proxy configuration, and deployment-specific validation remain part of G7-12.
- Awaiting CI on the updated code and workflow. Do not mark G7-12 complete yet.


## Trusted-host hardening checkpoint — 2026-12-28 (CI pending)

- Added configurable TrustedHostMiddleware; production must explicitly set `ANIME_PICKER_ALLOWED_HOSTS` to exact hostnames.
- Added a test for rejecting an untrusted Host header.
- Added deployment documentation and an environment example. Reverse-proxy forwarded-host trust and deployment-specific TLS/header behavior remain to be validated.


## Latest verified head — 2026-12-28

- PR #2 head: `8aed4cf7732bd7a5617ee37ac0f44c35fc192b87`; PR #2 remains Draft/open/unmerged.
- PR Run #468: https://github.com/askarne/anime-picker/actions/runs/52256167158 — all five jobs SUCCESS on this exact PR head.
- Python 3.14.10 regression: **187 passed in 0.85s**, 31 warnings; wheel verification confirms index.html, app.css, and app.js are packaged.
- Chromium browser E2E PASS against the real FastAPI app and HTTP endpoints with deterministic fake provider adapters; XSS text-safety and CSP checks passed.
- Live provider smoke PASS; official AniDB crosswalk PASS; live EpisodeResolver manifest integration PASS.
- G7-01 through G7-10 are accepted by current CI evidence. G7-07 browser automation is PASS, while manual cross-browser review remains outstanding.
- G7-11 is now PASS: the live Chromium job completed the actual UI→FastAPI→AniList/NekoBT/TsukiHime/SeaDex journey; manual cross-browser review remains a quality follow-up, not a blocker for this automated acceptance item.
- G7-12 remains PARTIAL: application CSP, TrustedHostMiddleware, bounded in-process throttling, and local deployment guidance are implemented; production reverse-proxy, distributed rate limiting, multi-worker behavior, observability, privacy/retention, and provider-terms reviews are not yet validated.
- Gate 7 remains IN PROGRESS. Gate 8 has not started.


## CSP compatibility detail

FastAPI Swagger UI and ReDoc routes are disabled because their default inline bootstrap scripts/styles conflict with the strict same-origin CSP. The machine-readable schema remains available at `/openapi.json`, with regression coverage for the disabled UI routes and working schema endpoint. This avoids weakening the application CSP with `unsafe-inline`.


## Live-upstream browser E2E — verification pending

- Added `scripts/live_browser_smoke.py` to start the production-configured FastAPI application (real provider adapters) and drive the full candidate-selection/search flow in Chromium.
- The browser journey searches AniList for a stable sample title, explicitly selects a candidate, submits a release search, and requires provider status entries for both NekoBT and TsukiHime. It also checks that no magnet URI is rendered and that no browser page errors occur.
- Added a separate `live-browser-smoke` GitHub Actions job. This is distinct from the deterministic fake-adapter browser regression and the lower-level live provider smoke.
- CI for this new live browser journey is pending. G7-11 remains PARTIAL until this job passes reliably.


## Live-upstream browser E2E result — 2026-12-28

- Push Run #485 and PR Run #486 both passed the new `live-browser-smoke` job.
- The browser journey used the real FastAPI app and real upstream adapters, searched AniList for Frieren, explicitly selected a candidate, ran the release search, verified NekoBT and TsukiHime status output in the browser, checked no magnet URI was rendered, and observed no browser page errors.
- In both runs, the deterministic fake-adapter browser regression, live-provider smoke, AniDB crosswalk, and Python regression jobs also passed.
- Regression on Push #485: **188 passed in 1.06s**, 33 warnings, Python 3.14.10; wheel package verification passed.
- The dependent live-manifest EpisodeResolver jobs also completed SUCCESS in both runs: NekoBT S02 10/10 with 2 extras; TsukiHime S01 28/28; TsukiHime S02 10/10.
- G7-11 is accepted for CI/browser integration. Manual cross-browser visual review remains a follow-up. G7-12 production deployment review remains open.


## Application capacity guardrails — CI PASS

- Added a non-blocking per-process search semaphore (default 4 concurrent `/api/search` requests) with HTTP 503 and `Retry-After: 2` when saturated.
- Added `Cache-Control: no-store` to API responses.
- Added deterministic concurrency regression coverage, including assertions that saturated 503 responses retain `Retry-After`, CSP, and `Cache-Control: no-store`.
- Push #521 and PR #522 both passed all six CI jobs. Python 3.14.10 regression: 189 passed, 35 warnings (0.99s on Push; 1.16s on PR).
- The controls are per-process safety controls, not shared multi-worker admission control. Production reverse-proxy/distributed limits remain required.
- Gate 7 remains IN PROGRESS; G7-12 production deployment review remains open.
