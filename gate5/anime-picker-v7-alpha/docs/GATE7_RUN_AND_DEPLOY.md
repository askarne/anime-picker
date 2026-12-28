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

- reverse-proxy TLS and trusted-host configuration;
- per-IP and per-route request rate limits;
- bounded concurrency and cache policy across workers;
- security headers and a restrictive CSP compatible with the final asset strategy;
- structured redacted logs and operational metrics;
- explicit privacy/retention policy and provider terms review.

Do not enable permissive CORS. The bundled UI calls the API on the same origin. If a separate frontend origin is introduced, use an explicit allowlist.

## Data-safety rules

- API responses never include magnet URIs or raw provider response payloads.
- Provider release identity is verified only by an explicit matching AniList ID; generic provider IDs and title-only matches stay unverified.
- External provider page links are rendered only for HTTPS URLs.
- No download or torrent-client action is implemented in this gate.

## Current status

This is deployment guidance for local evaluation, not a production-readiness certification. Gate 7 acceptance remains open until CI, browser interaction, and security review are complete.
