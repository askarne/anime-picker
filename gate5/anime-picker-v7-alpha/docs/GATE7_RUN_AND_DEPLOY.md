# Gate 7 — Local Run & Deployment Notes

## Install

Use Python 3.11 or newer. The current CI baseline is Python 3.14.10.

\`\`\`bash
cd gate5/anime-picker-v7-alpha
python -m pip install -e ".[dev]"
\`\`\`

## Run locally

\`\`\`bash
uvicorn anime_picker.main:app --host 127.0.0.1 --port 8000
\`\`\`

Open \`http://127.0.0.1:8000/\`. API documentation is available at \`/docs\`; liveness is \`/healthz\`.

## Optional NekoBT session

Public search is intended to work without a session. If an authorized account session is needed for an endpoint, provide it to the server process through \`NEKOBT_SSID\`. Never put it in browser storage, request bodies, query strings, source control, or logs.

## Deployment boundary

This Gate 7 alpha is a same-origin, single-process prototype. Do not expose it directly to the public internet yet. Before production deployment, add and verify:

- reverse-proxy TLS and explicit `ANIME_PICKER_ALLOWED_HOSTS` configuration for every accepted public hostname;
- reverse-proxy rate limits sized for the deployment and tested with multiple workers; the in-process limiter below is only a single-worker safety net;
- bounded concurrency and cache policy across workers;
- review and validate the restrictive same-origin CSP and security headers against the production reverse proxy and any added assets;
- structured redacted logs and operational metrics;
- explicit privacy/retention policy and provider terms review.

Do not enable permissive CORS. The bundled UI calls the API on the same origin. If a separate frontend origin is introduced, use an explicit allowlist.

## API request throttling

The API applies an in-process, per-socket-peer-IP fixed-window limit to `/api/*` routes. Defaults are 60 requests per 60 seconds and at most 4,096 tracked client IPs. Configure with `ANIME_PICKER_RATE_LIMIT`, `ANIME_PICKER_RATE_WINDOW_SECONDS`, and `ANIME_PICKER_RATE_LIMIT_MAX_CLIENTS`. The middleware ignores forwarded-IP headers; if deployed behind a reverse proxy, configure trusted proxy handling deliberately and enforce authoritative per-client limits at the proxy. The in-memory counter is process-local and is not a substitute for distributed rate limiting across workers.

The UI assets are externalized under `/static/app.css` and `/static/app.js`. The API sends a restrictive same-origin CSP (`default-src 'self'`, `script-src 'self'`, `style-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, and related directives) without `unsafe-inline` or `unsafe-eval`. Re-test the policy whenever new external assets or integrations are introduced.

## Data-safety rules

- API responses never include magnet URIs or raw provider response payloads.
- Provider release identity is verified only by an explicit matching AniList ID; generic provider IDs and title-only matches stay unverified.
- External provider page links are rendered only for HTTPS URLs.
- No download or torrent-client action is implemented in this gate.

## Current status

This is deployment guidance for local evaluation, not a production-readiness certification. Live-upstream browser E2E is now CI-verified (Push #485/#521 and PR #486/#522). Manual cross-browser visual review remains a quality follow-up. Gate 7 acceptance remains open because production deployment/security validation is incomplete.


## Browser verification

CI includes a Playwright Chromium smoke test for the static UI. It exercises the explicit identity-selection flow and checks that HTML-looking external title text is not interpreted as markup. The current test launches the real FastAPI app and exercises its HTTP endpoints using deterministic fake provider adapters; it verifies browser-to-API behavior, not live upstream provider connectivity. Production approval still requires a live backend end-to-end check and manual review on supported browsers.


## Content Security Policy

The static UI no longer uses inline script or style blocks. FastAPI serves `/static/app.css` and `/static/app.js`, and applies a restrictive same-origin CSP to responses. API tests assert the policy and verify the external assets are delivered. This is baseline application CSP coverage; production reverse-proxy headers, deployment host configuration, and any future external integrations still require review.


## Trusted hosts

FastAPI enforces `TrustedHostMiddleware`. The local default is `localhost,127.0.0.1,testserver`. Set `ANIME_PICKER_ALLOWED_HOSTS` to a comma-separated list of exact production hostnames (for example, `picker.example.com,api.example.com`). Do not use `*` in production. The middleware does not trust forwarded host headers; configure the reverse proxy and application host values deliberately.


## Latest CI evidence

Latest capacity-guardrail CI: Push #521 and PR #522 both passed all six jobs; Python 3.14.10 regression was 189 passed, 35 warnings. The suite includes deterministic Chromium browser regression, live-upstream Chromium browser journey, live provider smoke, official AniDB crosswalk, and live manifest EpisodeResolver. Production deployment remains unsupported until reverse-proxy, multi-worker, observability, and privacy/retention checks above are completed.


## API schema and CSP

The application disables FastAPI's built-in Swagger UI and ReDoc routes so the strict same-origin CSP does not silently break their inline bootstrap scripts or require a weaker policy. The OpenAPI document remains available at `/openapi.json` for compatible external tooling. The UI does not embed third-party scripts.


## Live-upstream browser validation

A separate Playwright CI job now drives the bundled UI through the real FastAPI app and live upstream AniList, NekoBT, TsukiHime, and SeaDex adapters using a read-only sample query. This complements, rather than replaces, the deterministic fake-adapter browser regression. The live browser job passed on Push #485 and PR #486. G7-11 automated browser/API integration is accepted; this is not a production deployment certification.


## Live browser CI evidence

Push #485 and PR #486 passed the live browser journey: real FastAPI app, AniList candidate selection, and actual NekoBT/TsukiHime provider search driven from Chromium. The job confirmed provider status output, no magnet URI in the UI, and no browser page errors. The dependent EpisodeResolver job also completed SUCCESS: NekoBT S02 10/10 with 2 extras, TsukiHime S01 28/28, and TsukiHime S02 10/10.


## Search concurrency and API caching

The application limits simultaneous `/api/search` requests per process with a non-blocking semaphore. The default is 4; configure it with `ANIME_PICKER_SEARCH_MAX_CONCURRENCY`. When capacity is exhausted, the request is rejected with HTTP 503 and `Retry-After: 2` rather than building an unbounded queue. API responses use `Cache-Control: no-store`. This is a per-process guardrail; deployments with multiple workers still require shared reverse-proxy limits and capacity planning.


## Capacity guardrail CI verification — 2026-12-28

Push #521 and PR #522 both completed all six jobs successfully. The Python 3.14.10 regression passed with 189 tests and 35 warnings (0.99s and 1.16s respectively). Coverage includes concurrent search saturation and confirms that early HTTP 503 responses preserve `Retry-After: 2`, the application CSP, and `Cache-Control: no-store`. Both runs also passed deterministic Chromium smoke, live-upstream Chromium browser journey, live provider smoke, official AniDB crosswalk, and live EpisodeResolver integration.

This verifies the application-level per-process guardrails only. It does not certify a production deployment. Shared multi-worker limits, reverse-proxy TLS/host/forwarded-header configuration, observability, privacy/retention, and provider terms remain open G7-12 review items.


## Personal Linux desktop use

The supported private-use path is a single local process on the user's Linux computer. It binds only to `127.0.0.1`; it does not expose a LAN or public network listener and does not require Docker, a reverse proxy, Redis, a domain, or a cloud host.

From this directory, run:

```bash
bash run-linux.sh
```

The launcher requires Python 3.11+, creates the local `.venv` if needed, installs the project, starts one Uvicorn worker on port 8000, checks `/healthz`, and opens the browser when `xdg-open` is available. The first run requires internet access to install Python dependencies and later provider searches require internet access. Logs and the PID file are stored in `.run/`; the virtual environment is stored in `.venv/`.

Stop the local server with:

```bash
bash stop-linux.sh
```

Optional port override: `ANIME_PICKER_PORT=8080 bash run-linux.sh`. Keep the listener on loopback; do not change the bind host to `0.0.0.0` for this private-use setup. The local launcher sets the search concurrency default to 2. No cloud service is involved, so the application is available only while this computer is running and the server process is active.
