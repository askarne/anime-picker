# Source integration inventory

Basis: docs/anime-picker-sources.txt and docs/ANIME_PICKER_COMPLETE_TECHNICAL_DOCUMENTATION/SOURCE_REGISTER.md.
This is an implementation inventory, not a claim of live availability.

| Source | Role | Current state |
|---|---|---|
| AniList | identity and relations | existing adapter |
| AniDB | episode identity | existing adapter; registered HTTP client required |
| NekoBT | releases and manifests | existing adapter; account may be required |
| TsukiHime | releases, manifests and crosswalk | existing adapter |
| SeaDex | curated release evidence | existing adapter |
| Jikan | episode metadata | public API discontinued; use Tenrai or a self-hosted endpoint; not identity proof |
| Kitsu anime | metadata and crosswalk | optional crosswalk adapter; ANIME_METADATA_CROSSWALKS=1; https://hummingbird-me.github.io/api-docs/ |
| MAL official | metadata | optional read-only lookup; MAL_CLIENT_ID required |
| Aniworks | ID mapping | optional anime ID mapping adapter; ANIME_METADATA_CROSSWALKS=1; https://aniworks.net/docs/mapping |
| AniSearch | metadata and ID crosswalk | AniMap-backed optional crosswalk; exact AniList/MAL/AniDB checks; metadata snapshot only |
| Tenrai | MAL-derived metadata | optional episode adapter; TENRAI_EPISODE_METADATA=1 |
| AnimeTosho original (.org) | historical archive | `animetosho` explicitly DISABLED; retired feed, no network requests |
| AnimeTosho NEW (.net) | releases and manifests | `animetosho_new` v1 adapter at feed.animetosho.net/json/v1; exact AniDB-ID series search, episode-ID binding, batch manifests; DISABLED on 404/410 or server failure |
| TokyoTosho | release listing | RSS autodiscovery, RSS query variants, HTML search; three hostname variants; detail pages add bytes/hash/seeders/magnet; identity still unverified |
| TokyoInsider | release listing | conservative reachability probe; DISABLED on Cloudflare 403, server failure or unknown search contract; no bypass |
| AniRena | release listing | optional search adapter; ANIRENA_BEARER_TOKEN required; title-only candidates |

Jikan's public API was discontinued in October 2026; the adapter reports DISABLED unless JIKAN_BASE_URL explicitly points to a self-hosted endpoint; Tenrai remains the public fallback. Both Jikan/Tenrai data are MAL-derived, not independent confirmation of MAL. Episode numbers from either source are metadata only and do not establish torrent file coverage. Rate limits, partial pages and errors must not be interpreted as empty results.

## Acceptance gates for each new source
1. Verify current official API, terms, authentication and rate limits; no bypass of access controls.
2. Record exact native ID and crosswalk provenance; reject conflicting IDs.
3. Capture sanitized real response fixtures and test pagination, errors and missing fields.
4. Verify episode/season coverage against file manifests; never infer from batch size.
5. Run offline regression tests and live checks separately; report unavailable services honestly.
6. Only enable release search after adapter, identity join, UI status and ranking tests pass.

References: https://docs.api.jikan.moe/ ; https://hummingbird-me.github.io/api-docs/ ;
https://animetosho.org/about/shutdown2 ; https://feed.animetosho.net/json/v1 ; https://wiki.nekobt.to/technical-details/json/ ;
https://api.tsukihime.org/redoc ; https://seadex.moe/about/ .

## Implementation notes (2026-12-28)
- Kitsu and Aniworks crosswalks are supplementary; no automatic episode binding or identity override.
- AniRena requires a user-provided bearer token. The adapter does not log in or upload. Search hits remain unverified without an exact native crosswalk.
- Original AnimeTosho .org stopped ingesting new releases in May 2026 and its feed server shut down in October 2026. AnimeTosho NEW is a separate successor at feed.animetosho.net/json/v1; this adapter searches by exact AniDB ID, resolves singles by AniDB episode ID and fetches batch manifests.
- Jikan, Kitsu, Aniworks, AniRena, AniMap, TokyoTosho, TokyoInsider and AnimeTosho NEW tests use mock HTTP responses. They do not establish live service availability.
- TokyoTosho and TokyoInsider are integrated with conservative fallback/status handling; aniSearch is read through AniMap; Tenrai and official MAL are integrated as supplementary metadata.
- Kitsu API reference: https://hummingbird-me.github.io/api-docs/ ; Aniworks mapping: https://aniworks.net/docs/mapping ; AniRena guide: https://www.anirena.com/guide ; archive notice: https://animetosho.org/about/shutdown2 .

## Source recovery and fallback research (2026-12-28)
- AniSearch: direct database access is not assumed. AniMap provides exact AniList-ID map lookup at /api/v1/map/anilist/{id}, then cached aniSearch metadata at /api/anisearch/{id}. Both directions' MAL/AniDB IDs are checked before reporting an OK crosswalk. AniMap data is a snapshot and cannot replace the selected AniList identity. https://animap.id/docs/map ; https://animap.id/docs/anisearch
- Five recovery paths were researched and encoded where supported: (1) AniMap's documented ID mapping; (2) Fribb/anime-lists cross-service mapping dataset; (3) TokyoTosho RSS autodiscovery; (4) TokyoTosho RSS query and HTML search across its three published hostnames; (5) AnimeTosho NEW at feed.animetosho.net/json/v1 JSON/Newznab endpoint patterns. TokyoInsider remains disabled rather than bypassing Cloudflare. https://github.com/Fribb/anime-lists
- AnimeTosho original .org updates stopped 2026-05-09 and its feed/storage server was scheduled to expire in October 2026. The separate AnimeTosho NEW is a separate continuation at feed.animetosho.net/json/v1. The original .org feed is retired. The v1 adapter uses exact AniDB series IDs and file-detail manifests; title fallback remains unverified. advertises a successor feed; this adapter tries JSON and Newznab forms. The exact-series and manifest smoke passed on 2026-12-28. https://animetosho.org/about/shutdown2 ; https://github.com/sinnafuls/hayase-ext ; https://github.com/0-nj/SubSyncer
- TokyoTosho RSS autodiscovery and hostname fallbacks are best-effort. Its current response schema and identity fields are not verified; all hits remain unverified.
- TokyoInsider homepage returned HTTP 200 in the live health probe, but this is not evidence that download/search endpoints work. The published downloader reports Cloudflare blocking and the site terms prohibit automated scraping at scale; the adapter therefore remains DISABLED until a supported API/permission is verified. No challenge bypass or session-cookie scraping is implemented.
- Tenrai's own docs confirm Jikan-compatible anime/episode endpoints and public rate limits. Tenrai is a third-party MAL-derived source, not an independent identity authority. https://api.tenrai.org/documentation ; https://api.tenrai.org/documentation/endpoints

## Follow-up (2026-12-28)
- MAL public anime details use the selected MAL ID and a registered application client ID (MAL_CLIENT_ID); no account mutations.
- Tenrai is optional MAL-derived episode metadata, not independent corroboration. Mock tests do not establish live availability. https://api.tenrai.org/documentation/endpoints
- The original AnimeTosho .org feed is retired; the successor adapter targets feed.animetosho.net/json/v1 with fallbacks and marks the provider disabled if all known endpoints return 404/410.
- TokyoInsider is integrated as a conservative probe and reports DISABLED when Cloudflare blocks access or the search contract is unknown.
- TokyoTosho has RSS autodiscovery, RSS/HTML fallback attempts and hostname variants; title-only results remain unverified.
- AniSearch metadata is available through AniMap snapshot crosswalk when exact IDs match; otherwise it reports EMPTY/PARTIAL/UNAVAILABLE.
- Title-only AniRena and AnimeTosho hits are always unverified, even if their raw payload contains an AniList ID.
- Added offline tests for MAL, Tenrai, AniMap, TokyoTosho, TokyoInsider, AnimeTosho and AniRena token rotation. Execution and live verification still required.

- TokyoTosho detail-page enrichment is bounded to 20 candidates with four concurrent requests; only official TokyoTosho hostnames are fetched. Size/hash/seeders/magnet are parsed from details pages; title matching never verifies anime identity.
- AnimeTosho NEW manifests are fetched for at most eight batch releases per query, with three concurrent detail requests. Single releases bind by exact AniDB episode ID only after the registered AniDB metadata crosswalk validates.

## Live Gate 6 evidence (2026-12-28)
- Official AniDB HTTP XML verified two season crosswalks against exact MAL resource IDs and complete regular-episode sequences: 28 episodes for one season and 10 for the next. Credentials are read from GitHub Actions secrets and are not emitted in logs.
- Live provider smoke: NekoBT search/detail HTTP 200 (12 files); TsukiHime search/detail HTTP 200 (28 files); TsukiHime second-season detail HTTP 200 (10 files); SeaDex lookup HTTP 200 (one entry).
- Live manifest resolution passed 3/3: NekoBT S02 (10 resolved, 2 extras), TsukiHime S01 (28 resolved), TsukiHime S02 (10 resolved).
- These live checks establish the current NekoBT/TsukiHime/SeaDex and AniDB infrastructure only. AnimeTosho NEW, TokyoTosho, TokyoInsider, AniMap, AniRena, Tenrai and MAL are covered by offline adapter tests; their production endpoints still require separate live health verification.

- Live optional-source health probe (2026-12-28): AnimeTosho NEW search HTTP 200; TokyoTosho search HTTP 200; AniMap, Kitsu, Aniworks and Tenrai HTTP 200; TokyoInsider homepage HTTP 200 but integration remains DISABLED (no supported downloader/API contract); public Jikan DISABLED; AniRena and official MAL AUTH_REQUIRED without credentials.
- The AnimeTosho NEW exact-series/manifest smoke resolves AniMap's AniList/MAL/AniDB crosswalk first, then calls the provider's AniDB-scoped series endpoint and detail endpoint. A missing exact crosswalk disables this optional live smoke rather than falling back to title-based identity.

- AniMap fallback order is now: AniList-keyed route → MAL-keyed route → Fribb static crosswalk. The AniDB ID is accepted for AnimeTosho NEW only when the crosswalk returns the selected AniList ID and selected MAL ID without conflict; official AniDB resource matching is then checked before episode resolution.

- Live AnimeTosho NEW identity-to-manifest probe (2026-12-28): AniMap/Fribb crosswalk confirmed AniList 154587 ↔ MAL 52991 ↔ AniDB 17617; /json/v1/series/anidb/17617 returned HTTP 200 with one sample release; the BTIH-first torrent detail endpoint returned HTTP 200 with a 28-file manifest. The probe stores only IDs and file counts, not hashes or magnets.

- Gate 7 regression on 2026-12-28: 266 tests passed; 49 non-failing dependency/deprecation warnings. The separate Gate 6 full run passed unit/regression, local browser smoke, live browser journey, live provider smoke, AniDB crosswalk and 3/3 live manifest episode-resolution checks.

## Provider recovery follow-up (2026-12-29)
- Shared Retry-After parsing now supports both delta-seconds and HTTP-date, including past dates and invalid/non-finite values.
- TokyoTosho discovered RSS feeds now carry the requested search terms instead of returning an unfiltered global feed. Title-only results remain unverified.
- Public Jikan remains disabled; Tenrai is the existing MAL-derived replacement. TokyoInsider remains disabled without a supported API. AniRena and official MAL require user credentials; no authentication bypass is attempted.
- Gate 7 regression on this branch is pending; see the branch Actions runs for results.
