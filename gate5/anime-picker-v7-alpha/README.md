# Anime Picker v7 — Core Alpha

An isolated rebuild of Anime Picker. This branch does not modify or overwrite v5.8.15 or v6.2.0.

## Included

- Domain models with namespaced external IDs and full episode identity.
- Conservative title classification and corrected WEB-only ranking.
- Initial outbound URL allowlist guard.
- TsukiHime and nekoBT HTTP adapters using an injectable shared `httpx.AsyncClient`.
- SeaDex read-only lookup by verified AniList ID, with expanded torrent metadata and conservative BEST/ALT handling.
- AniList GraphQL candidate search via POST, preserving namespaced AniList/MAL IDs, title aliases, season metadata, and franchise relations without auto-selecting a candidate.
- Explicit provider statuses for empty results, rate limits, authentication, transport failures, and schema drift.
- Concurrent search orchestration with per-provider timeout and failure isolation.

## Install and test

```bash
python -m pip install -e ".[dev]"
python -m pytest -v
```

Tests are offline and use `httpx.MockTransport`; passing them is not proof that live providers are currently available. SeaDex fixtures are synthetic, not captured live responses.

## Important boundaries

- SeaDex `UNMUXED` detection is not implemented; an empty torrent relation is not treated as proof of UNMUXED.
- AniDB adapter, confidence-scored canonical identity resolution, user-confirmed candidate selection, and episode graph construction are not implemented.
- The RSS allowlist helper is not a complete SSRF defense. Production networking must validate DNS/IP results and every redirect target.
- The current adapters are first-pass contract implementations. Capture and validate live responses before declaring production compatibility.

See `IMPLEMENTATION_STATUS.md` and `docs/PROVIDER_CONTRACTS.md` for details.


## Run privately on Linux

For personal use on your own Linux computer, from this directory run:

```bash
bash run-linux.sh
```

This creates a local Python virtual environment, installs the app, binds the server only to `127.0.0.1:8000`, checks readiness, and opens the browser when supported. Stop it with `bash stop-linux.sh`. Python 3.11+ and internet access for initial dependency installation/provider requests are required. No public hosting, Docker, domain, or cloud server is needed. See `docs/GATE7_RUN_AND_DEPLOY.md` for details.
