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
| Jikan / MAL | episode metadata | optional Jikan adapter; JIKAN_EPISODE_METADATA=1; not identity proof |
| Kitsu anime | metadata and crosswalk | optional crosswalk adapter; ANIME_METADATA_CROSSWALKS=1; https://hummingbird-me.github.io/api-docs/ |
| MAL official | metadata | optional read-only lookup; MAL_CLIENT_ID required |
| Aniworks | ID mapping | optional anime ID mapping adapter; ANIME_METADATA_CROSSWALKS=1; https://aniworks.net/docs/mapping |
| AniSearch | metadata | pending access verification |
| Tenrai | MAL-derived metadata | optional episode adapter; TENRAI_EPISODE_METADATA=1 |
| AnimeTosho | historical releases | optional feed adapter; ANIMETOSHO_ARCHIVE=1; not a fresh source |
| TokyoTosho | release listing | pending Pico schema and access verification |
| TokyoInsider | release listing | pending; no verified API contract |
| AniRena | release listing | optional search adapter; ANIRENA_BEARER_TOKEN required; title-only candidates |

Jikan is MAL-derived, not independent confirmation of MAL. Its public service availability must be checked; the adapter is disabled by default. Episode numbers from this source are metadata only and do not establish torrent file coverage. Rate limits, partial pages and errors must not be interpreted as empty results.

## Acceptance gates for each new source
1. Verify current official API, terms, authentication and rate limits; no bypass of access controls.
2. Record exact native ID and crosswalk provenance; reject conflicting IDs.
3. Capture sanitized real response fixtures and test pagination, errors and missing fields.
4. Verify episode/season coverage against file manifests; never infer from batch size.
5. Run offline regression tests and live checks separately; report unavailable services honestly.
6. Only enable release search after adapter, identity join, UI status and ranking tests pass.

References: https://docs.api.jikan.moe/ ; https://hummingbird-me.github.io/api-docs/ ;
https://animetosho.org/about/shutdown ; https://wiki.nekobt.to/technical-details/json/ ;
https://api.tsukihime.org/redoc ; https://seadex.moe/about/ .

## Implementation notes (2026-12-28)
- Kitsu and Aniworks crosswalks are supplementary; no automatic episode binding or identity override.
- AniRena requires a user-provided bearer token. The adapter does not log in or upload. Search hits remain unverified without an exact native crosswalk.
- AnimeTosho is an archive only. The operator announced a stop to new torrents in May 2026 and planned site closure in May 2027; feed availability is not guaranteed.
- Jikan, Kitsu, Aniworks, AniRena and AnimeTosho tests use mock HTTP responses. They do not establish live service availability.
- TokyoTosho Pico, TokyoInsider, AniSearch, Tenrai and official MAL remain pending; do not enable guessed endpoints.
- Kitsu API reference: https://hummingbird-me.github.io/api-docs/ ; Aniworks mapping: https://aniworks.net/docs/mapping ; AniRena guide: https://www.anirena.com/guide ; archive notice: https://animetosho.org/about/shutdown2 .

## Follow-up (2026-12-28)
- MAL public anime details use the selected MAL ID and a registered application client ID (MAL_CLIENT_ID); no account mutations.
- Tenrai is optional MAL-derived episode metadata, not independent corroboration. Mock tests do not establish live availability. https://api.tenrai.org/documentation/endpoints
- AnimeTosho feed/API server was reported shut down in October 2026; do not rely on the archive adapter. https://otakudown.com/anime-tosho-shuts-down-downloads-feeds/ . Adapter remains opt-in.
- TokyoInsider: no supported API verified; no automated integration implemented. Respect site terms and access controls.
- TokyoTosho: RSS advertised, but exact feed contract and identity mapping remain unverified; no guessed parser enabled.
- AniSearch: documentation access blocked; no integration implemented.
- Title-only AniRena and AnimeTosho hits are always unverified, even if their raw payload contains an AniList ID.
- Added offline MAL and Tenrai tests; execution and live verification still required.
