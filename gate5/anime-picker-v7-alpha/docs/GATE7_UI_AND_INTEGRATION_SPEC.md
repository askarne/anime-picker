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
| G7-01 | FastAPI app and health endpoint | Implemented; regression PASS #372; follow-up CI pending |
| G7-02 | Candidate alternatives/reasons, no auto-confirm | Implemented; regression PASS #372; follow-up CI pending |
| G7-03 | Search requires fresh, user-selected AniList candidate | Implemented; regression PASS #372; follow-up CI pending |
| G7-04 | Exact-ID release binding; no generic-ID/title-only binding | Implemented; regression PASS #372; follow-up CI pending |
| G7-05 | Shared orchestrator and provider option isolation | Implemented; regression PASS #372; follow-up CI pending |
| G7-06 | AniList-scoped SeaDex and exact-BTIH enrichment | Implemented; regression PASS #372; follow-up CI pending |
| G7-07 | Safe DOM text rendering, no inline event handlers | Implemented; browser verification pending |
| G7-08 | Per-provider status and partial-failure visibility | Implemented; regression PASS #372; follow-up CI pending |
| G7-09 | No magnets, raw payloads, or credentials in public responses | Implemented; regression PASS #372; follow-up CI pending |
| G7-10 | Bounded input validation | Implemented; tests pending |
| G7-11 | Live UI/API and browser smoke | API test coverage added; browser automation/manual verification pending |
| G7-12 | Deployment documentation and security review | Not started |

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
