# Gate 7 current status — 2026-12-28

- Gate 7 started with user approval on 2026-12-28.
- Working branch: `gate7/ui-integration`; base: Gate 6 accepted head `c260bc1741975f6732bbfb8e131cbba49f5aaf3a`.
- Initial vertical slice added: FastAPI app, ASGI entry point, browser UI, AniList candidate selection, NekoBT/TsukiHime orchestration, SeaDex lookup, exact-ID-only release eligibility, and API tests.
- Latest PR head CI Run #468 passed all five jobs: Python 3.14.10, **187 tests passed in 0.85s** (31 warnings), wheel asset packaging, Chromium + real FastAPI browser E2E, live provider smoke, official AniDB crosswalk, and live EpisodeResolver manifest integration. API tests cover exact AniList gating, explicit candidate selection, SeaDex exact-BTIH enrichment, bounded rate limiting, CSP, TrustedHost rejection, homepage/assets, and no-magnet output. Production deployment review and live-upstream browser journey remain open. Gate 7 is **IN PROGRESS**, not complete.
- Gate 6 branch and PR #1 remain unchanged; no merge or closure has been performed.

# Anime Picker v7 — Implementation Status

## Current Gate 6 acceptance status — 2026-12-28

- **Gate 6 acceptance: COMPLETE** on the defined acceptance matrix; latest implementation and documentation validation is recorded in Push #364 and PR #366 below.
- Push CI #364: all four jobs passed; Python 3.14.10 full suite **173 passed in 0.59s**; live provider smoke **6/6**; official AniDB crosswalk **PASS**; live manifest resolver **3/3**. https://github.com/askarne/anime-picker/actions/runs/52249416218
- PR CI #366: all four jobs passed; Python 3.14.10 full suite **173 passed in 0.56s**; live provider smoke **6/6**; official AniDB crosswalk **PASS**; live manifest resolver **3/3**. https://github.com/askarne/anime-picker/actions/runs/52249434161
- Official AniDB crosswalks: S01 AID 17617 / MAL 52991 / AniList 154587 (28 episodes); S02 AID 18886 / MAL 59978 / AniList 182255 (10 episodes). The 38 real episode IDs are preserved in `tests/fixtures/anidb/frieren_official_crosswalk_bindings.json`.
- Live manifest integration: NekoBT S02 10/10; TsukiHime S01 28/28; TsukiHime S02 10/10. OP3/ED3 remain non-episode extras. No positional use of NekoBT media_episode_ids.
- Optional-field review: strict tests now reject malformed provider rows and malformed SeaDex optional fields; live smoke validates the observed NekoBT, TsukiHime, and all returned SeaDex entries/torrents/files. This is representative live-sample coverage, not a claim that every future provider record is schema-identical.
- PR #1 remains **Draft/open/unmerged**. Gate 7 (UI & Integration) and Gate 8 (Regression & Release) have **not started** and require the user's approval.
- The historical sections below document prior milestones; where their status differs, this current section and the later dated verification records supersede them.


**Build:** Core Alpha + SeaDex Gate 1 + AniList Gate 2 + Identity Gate 3 + AniDB Gate 4  
**Date:** 2026-12-27  
**Status:** isolated development branch; v5/v6 archives remain unchanged.

## Implemented

- Typed domain primitives: namespaced external IDs, episode keys, release/file models, provider status, SeaDex state.
- Conservative title parser and episode-aware ranking from the first alpha.
- Allowlist-based RSS URL validation (configuration-level guard only).
- Shared provider HTTP base with injected `httpx.AsyncClient`, bounded timeout, no automatic redirects, and safe error summaries.
- TsukiHime torrent search adapter: query/limit/offset and optional filters; 429 status and `Retry-After` handling; normalized releases.
- nekoBT torrent search adapter: public search without credentials; documented `sort_by` parameter; optional server-side `ssid` cookie; 401/403 and 429 classification; preserve `media_episode_ids` and `media_id` as source metadata.
- SeaDex read-only lookup by verified AniList ID, using the documented PocketBase `entries` collection and expanded `trs` relation.
- SeaDex torrent metadata is kept separate from Anime Picker `Release` records. Explicit `isBest` values map to BEST/ALT; missing values remain NONE.
- Redacted/private SeaDex hashes never produce magnet links. Empty torrent relations are not mislabeled UNMUXED.
- SeaDex fixtures are explicitly synthetic contract fixtures; no live payload capture is claimed.
- Provider schema mismatch is surfaced as `INVALID_SCHEMA`, not silently treated as an empty result.
- Search orchestrator executes providers concurrently under a global semaphore; timeout, adapter exceptions, and invalid adapter return values are isolated per provider. Exception messages are intentionally not exposed because they may contain secrets.
- Magnet construction only occurs for a 40-character hexadecimal BTIH; arbitrary IDs and 64-character hashes are not mislabeled as BTIH.
- Development dependencies are declared as `.[dev]`; pytest-asyncio strict mode and fixture loop scope are configured.

## Verification

```text
python -m pytest -q
27 passed
```

Tests use `httpx.MockTransport`; they do not depend on live third-party services. The five SeaDex tests cover request parameters, relation expansion parsing, BEST/ALT classification, redacted hash safety, rate-limit handling, schema mismatch, and the rule that an empty relation is not proof of UNMUXED.

## Not implemented / explicit blockers

- Live SeaDex contract verification against the current production host and representative payloads. The fixtures in this branch are synthetic.
- A verified explicit SeaDex UNMUXED field/contract. Do not infer it from an empty torrent list.
- Independent `torrents` and `releaseGroups` collection fetching: current adapter uses the documented `entries` lookup with expanded `trs`, and does not guess additional join keys.
- Full cross-provider episode graph and release-to-episode resolution (AniDB source IDs are now available, but not yet joined to all release providers).
- Durable cache/persistence, retry scheduler, UI, and complete API routes.
- DNS/IP-aware outbound URL validation and redirect revalidation. The current RSS validator alone is not a complete SSRF defense.

## Next gate

1. User-run Gate 4 regression on Python 3.14.10 and review the test output.
2. Verify AniDB client registration and live XML shape only after the offline gate passes; capture a sanitized fixture without account data.
3. Implement the episode identity graph and connect AniDB episode IDs to release-provider episode metadata.
4. In a separate SeaDex validation task, confirm the live `entries`/`trs` contract and any explicit UNMUXED representation.

## Gate 2 — AniList identity candidates

- Added a read-only AniList GraphQL search adapter using HTTP POST and variables (query text is never interpolated into GraphQL source).
- Search returns a candidate list; it does not select or resolve the first result automatically.
- Candidate records preserve AniList ID, optional MAL ID, four title variants, synonyms, format, status, season year, episode count, country of origin, and typed franchise relations.
- HTTP 429 preserves `Retry-After`; HTTP/auth/transport failures and GraphQL schema drift are classified explicitly.
- GraphQL responses with both errors and usable data are marked `PARTIAL`, with valid candidates retained.
- Added six offline MockTransport tests for POST/variables, multiple candidates, ID namespaces, relations, rate limiting, malformed schema, empty queries, and partial GraphQL data.

Verification for this gate: `python -m pytest -q` → **33 passed** (27 Gate 1 + 6 AniList).

Still not implemented at Gate 2: live AniList response verification, persistence, UI, and full outbound DNS/IP validation. Confidence scoring and AniDB adapter were added in later gates below.


## Gate 3 — Identity resolver

- Added namespaced identity query and conservative confidence scoring across AniList title variants, synonyms, year, format, country, and explicit external IDs.
- Resolution never creates a canonical identity automatically; a separate explicit confirmation operation is required. Ambiguous, unmatched, and out-of-list selections are rejected.
- External IDs are compared namespace-by-namespace; supplying multiple IDs requires every supplied ID to match the same candidate.
- Verification for this gate: **45 passed** (user-run on Python 3.14.10 / pytest 9.2.0).

## Gate 4 — AniDB HTTP XML adapter

- Added read-only AniDB `anime` HTTP XML adapter with registered client name/version, strict two-second request pacing, bounded 24-hour in-memory cache, and single-flight deduplication.
- Parses anime kind, AniDB episode IDs, typed episode numbers, titles, air dates, update dates, and related anime relations. TV/SPECIAL/OVA/ONA/MOVIE are kept distinct at anime level.
- Maps AniList to AniDB only through an exact MAL external-ID match in AniDB resource type 2; no title-based mapping.
- Absolute episode numbers and season numbers are not fabricated; absolute number remains unresolved because this HTTP XML record does not provide a verified absolute-number field.
- Added synthetic XML fixture and offline tests for schema validation, type handling, specials, identity mapping, cache, single-flight, rate limiting, API errors, and response-ID mismatch.
- Verification in the build environment: `python -m pytest -q` → **60 passed** on Python 3.13.5. User-side Python 3.14.10 verification is still required.
- `python -m pip check` reports an unrelated pre-existing environment conflict: `moviepy 2.2.1` requires `pillow<12.0`, while the environment has Pillow 12.3.0. No project dependency was changed to mask this global conflict.

### Gate 4 limitations before production

- No live AniDB request was made. The official AniDB wiki endpoint was inaccessible during implementation; the HTTP/XML contract was cross-checked against established client implementations.
- The AniDB type-2 → MAL mapping convention should be confirmed against a current live XML response before production use.
- The current HTTP XML episode records do not expose a verified absolute numbering field; absolute numbering remains unresolved.


## Gate 5 — Episode Resolver (candidate)

Implemented conservative episode lookup, explicit numbering bindings and ambiguity handling. See `docs/EPISODE_RESOLVER.md`. Local test suite: 76 passed on the build environment; user Python 3.14 validation pending. No live API verification.


## Gate 6 — Release Discovery & Ranking (implementation in progress)

- Added conservative cross-provider deduplication. Valid 40-character hexadecimal and 32-character base32 BTIH values are canonicalized; distinct valid hashes are never merged merely because titles match.
- Hashless candidates use an exact provider-independent fingerprint. Duplicate records retain source provider names, source URLs, and provider-specific IDs.
- Ranking now requires an exact anime_identity match. Missing identity is not treated as a wildcard; non-positive sizes and invalid episode numbers are rejected from recommendations.
- Smallest WEB remains WEB-only and is grouped by exact season, episode type, and episode number. No Blu-ray/OTHER fallback is permitted.
- Smallest Blu-ray batch now requires a known season and a file manifest whose files all resolve to that same season. Unknown, missing, and multi-season manifests are diagnosed and excluded from the winner.
- Best-overall ranking exposes a deterministic per-release explanation. SeaDex BEST, ALT, NONE, and UNMUXED remain distinct; UNMUXED is explicitly labelled as requiring processing.
- Added provider status, candidate counts, rejection counts, batch diagnostics, SeaDex coverage, and deduplication conflict reporting to the ranking report.
- Added focused Gate 6 acceptance tests for identity isolation, batch manifests, hash deduplication/provenance, distinct hashes, SeaDex states, and invalid sizes.
- Added a GitHub Actions workflow targeting Python 3.14.10 for Gate 6 branch pushes and pull requests.

### Gate 6 verification status

- Implementation commits are isolated on `gate6/release-discovery-ranking`; draft PR #1 remains open and unmerged.
- Pre-Gate-6 baseline reported by the user: **77/77 tests** on Python 3.14.10. This is retained as the user's Gate 1–5 regression baseline.
- GitHub Actions run #96 on commit `91ed91a9c904917146f62681ff66532959a4a925` passed on Python 3.14.10: **117 passed in 0.23s**. Run: https://github.com/askarne/anime-picker/actions/runs/52217395256
- The passing suite includes provider normalization → confirmed identity → EpisodeKey binding → BTIH deduplication → ranking, provider-supplied batch manifest normalization, resolver-confirmed file mappings, malformed sizes/seeders/episode/hash values, batch season/confidence checks, duplicate provider names, atomic confidence validation, and SeaDex state preservation through deduplication.
- Provider file manifests are preserved when present in a provider payload. Their episode mappings begin with zero resolver confidence and cannot win the Blu-ray batch recommendation until Gate 5 EpisodeKey binding confirms them.
- All tests remain deterministic/offline. No live provider contract test or production API verification is claimed.
- Earlier failed CI attempts exposed and led to fixes for unsafe seeder sorting, incomplete confidence gating, and a missing diagnostics argument in hashless provenance merging. Run #96 includes these fixes.

### Remaining Gate 6 work

1. Confirm current live provider APIs actually return a `files` array for the providers that support batch metadata; the normalizer supports it, but no live schema claim is made.
2. Review ranking policy against representative real provider fixtures, especially SeaDex designation conflicts and the balance between release kind, seeders, and size.
3. Complete the Gate 6 acceptance-matrix review and document any live-contract checks that remain blocked.
4. Keep the PR in draft until these integration and acceptance checks are complete; do not merge into `main` yet.


### Gate 6 review branch

- Draft pull request: https://github.com/askarne/anime-picker/pull/1
- The draft is not merged; main remains the integration target and is not carrying the Gate 6 implementation.
- The latest changes include explicit EpisodeKey absolute-number preservation, Gate 5-to-release binding helpers, batch file binding, and provider-result aggregation. These changes postdate the 85-test CI run and require the PR's current-head regression run.


### Gate 6 provider detail and SeaDex integration update

- NekoBT batch candidates without an inline manifest now fetch the documented `/torrents/{id}` JSON detail endpoint; `files[].length` is normalized as bytes.
- TsukiHime batch candidates without an inline manifest now fetch the documented `/v1/torrents/{id}` detail endpoint.
- Detail lookups are restricted to batch candidates missing file metadata and bounded to four concurrent requests per adapter. Failures remain visible as `PARTIAL` provider results with warnings; search results are retained.
- SeaDex BEST/ALT designations now attach to existing releases only by exact valid BTIH match. Private/redacted hashes and title-only matches are not joined; conflicting designations are left unapplied and diagnosed.
- SeaDex file lists can supply a descriptive manifest when a matching release has none. File episode confidence remains zero until Gate 5 resolver binding.
- SeaDex aggregate size falls back to the sum of validated `files[].length` values when the API omits a usable aggregate size.
- Official provider contract references reviewed: NekoBT JSON API documentation and TsukiHime API documentation. Contract review is documentation-based; no live production requests are claimed by the offline CI tests.
- These changes are under CI on the current Gate 6 branch head. The latest successful complete CI before this integration was 117 tests; do not reuse that count as evidence for the current head until its run completes.

- SearchOrchestrator now supports a `provider_options` mapping so NekoBT credentials/filters are passed only to NekoBT and never leaked to unrelated adapters. Unknown provider names and invalid option containers are rejected before requests.

### Latest Gate 6 integration verification

- Code head `64de56469654f124d1d98ffecc2ed3ba2b91426b`: **127 passed in 0.24s** on Python 3.14.10.
- Push CI: https://github.com/askarne/anime-picker/actions/runs/52219471019
- Pull Request CI: https://github.com/askarne/anime-picker/actions/runs/52219475004
- Subsequent changes at `315661a` and `0aa1aea` update documentation only. Their CI runs are pending at the time of this update.
- Current live endpoint smoke checks were not completed. NekoBT and TsukiHime detail endpoint shapes were reviewed against their published API documentation; no claim of successful live API requests is made.
- The Gate 6 PR remains open, draft, and unmerged. The branch is four commits behind main by history, but the four main-only commits have no file diff from the common ancestor (the main restoration sequence); PR mergeability currently reports true.


### Gate 6 current-head verification and acceptance review (2026-12-28)

- Commit `817f284981c8de5d7062f463fc6853bb830928d6` adds three ranking-policy regression tests: TV/SPECIAL episode-type isolation, SeaDex/release-kind lexicographic priority, and seeder-before-size ordering within equal curation/release-kind groups.
- GitHub Actions run #149 passed on Python 3.14.10: **130 passed in 0.42s**. Run: https://github.com/askarne/anime-picker/actions/runs/52219924562
- The test log confirms the exact interpreter assertion and full pytest suite completed successfully.
- The acceptance matrix is now recorded in `docs/GATE6_RELEASE_DISCOVERY_AND_RANKING_SPEC.md`. TV/SPECIAL and UNKNOWN episode types have direct coverage; dedicated OVA/ONA/MOVIE pairwise collision tests remain outstanding and are not marked passed.
- Ranking policy is explicitly tested as lexicographic: SeaDex state → release kind → seeders → size, with deterministic tie-breaking. This is distinct from smallest-WEB and Blu-ray-batch selection.
- Live provider smoke tests remain unverified. Published API documentation and offline adapter fixtures are not evidence of live availability.
- PR #1 remains draft and unmerged. Gate 6 is not yet declared closed because the remaining acceptance items above are still open.


### Gate 6 type-isolation completion

- Added `test_all_known_episode_types_have_independent_episode_pools` for TV, SPECIAL, OVA, ONA, and MOVIE, using identical season/episode coordinates to prove no cross-type collision.
- Push CI run #154 for commit `f08eeeb58280390df7f7f948c7e3b185a167d2bf` passed on Python 3.14.10: **131 passed in 0.41s**. Run: https://github.com/askarne/anime-picker/actions/runs/52220985493
- Gate 6 acceptance matrix now records episode-type isolation as PASS. Live provider smoke tests remain outstanding; no API availability claim is made.


### Gate 6 fixture audit — 2026-12-28

A source-level review of the committed provider test data was completed. This audit distinguishes synthetic contract mocks from captured provider responses:

- **SeaDex:** `tests/fixtures/seadex/entries.json` is explicitly synthetic. It contains placeholder entry/torrent IDs, a fabricated 40-character hash, an Example-Subs release, and a redacted hash. The `releaseGroups.json` and `torrents.json` samples are also explicitly synthetic and intentionally omit relationship fields. These files are useful for deterministic parser tests, not evidence of a current production payload.
- **NekoBT:** adapter tests use inline `httpx.MockTransport` responses rather than committed response fixtures. They exercise the search envelope (`data.results`), `media_episode_ids`, the detail envelope (`data.files`), and file `path/length/offset` fields. They are mock contract examples, not captured responses.
- **TsukiHime:** adapter tests likewise use inline mocked responses. They exercise the search `results` envelope and detail `results[0].files` with `path/length`. They are not captured production responses.
- **Covered edge cases:** SeaDex BEST/ALT, redacted hashes, rate limits, invalid response shapes, empty torrent lists, and file-length size fallback have direct tests. Conflicting SeaDex states are covered in release-discovery tests. Incomplete, unresolved, and multi-season batch eligibility is covered by ranking tests.
- **Evidence boundary:** no sanitized live response capture from NekoBT, TsukiHime, or SeaDex is currently committed. Therefore fixture review is complete, but representative real-payload validation remains **NOT VERIFIED** and must not be reported as passed.

The remaining Gate 6 external dependency is a permitted, read-only live smoke check and/or sanitized real response samples. No credentials, private hashes, or personal data should be committed.


### Latest Gate 6 verification — 2026-12-28

- Branch head under test: `4f680d0aac0cbba07b3f10ddf90b9d71d19ffca0`.
- Push workflow run #161: **success**, Python **3.14.10**, full suite **131 passed in 0.43s**.
- Pull-request workflow run #162: **success**, Python **3.14.10**, full suite **131 passed in 0.26s** on the generated PR merge ref.
- These runs verify the deterministic regression suite only. They do **not** verify live NekoBT, TsukiHime, or SeaDex availability or current production response schemas.
- Direct live endpoint GET attempts from the available inspection environment were rejected as inaccessible. This is an access-path limitation, not evidence that the providers are down. Live provider verification remains **BLOCKED / NOT VERIFIED**.


### Live provider verification and TsukiHime detail compatibility — 2026-12-28

- GitHub Actions run #243 tested commit `a223b9c7de3e2faa7bdecec9529d0e9f43cea8da`: **success**. Run: https://github.com/askarne/anime-picker/actions/runs/52236141150
- Python **3.14.10**; full regression suite: **146 passed in 0.53s**. The uploaded JUnit report independently records 146 tests, 0 failures, 0 errors, and 0 skipped.
- Read-only live provider verification: **5/5 operations passed**:
  - NekoBT search: HTTP 200, 2 rows.
  - TsukiHime search: HTTP 200, 2 rows.
  - NekoBT detail: HTTP 200, 12 file entries. File records expose `path`, `name`, `length`, and `offset`.
  - TsukiHime detail: HTTP 200, 28 file entries. File records expose `filename`, `size`, `state`, `audiolangs`, `sublangs`, checksum fields, and link/attachment fields.
  - SeaDex lookup: HTTP 200, 1 matching AniList entry with 2 expanded torrent records; each observed torrent had 10 file entries. Torrent records expose `infoHash`, `isBest`, `dualAudio`, `releaseGroup`, `tracker`, `url`, and `files`; file entries expose `name` and `length`.
- Live payload evidence artifact: `gate6-live-provider-evidence`, artifact ID `18024898915`. It stores response metadata and field names only; it does not store raw provider payloads, hashes, magnets, or download URLs.
- JUnit artifact: `gate6-regression-junit`, artifact ID `18026376179`.
- The live detail probe exposed a TsukiHime response variant where the detail object is at the JSON root rather than under `data`. The provider adapter now accepts both forms; a regression test covers the root-object form.
- An earlier probe attempt received HTTP 500 from NekoBT. A single bounded retry for transient 500/502/503/504 responses was added to the smoke workflow. The subsequent run passed all five operations.
- Evidence scope: these checks establish the observed public search/detail and SeaDex lookup response shapes at the run time and the tested field presence. They do not establish every possible provider record, all optional field value types, correctness of every file-to-episode mapping, or the availability of all endpoints indefinitely.
- Gate 6 remains open pending full field-level contract review, mapping/identity validation against representative production records, and remaining acceptance-matrix items. PR #1 remains Draft and unmerged; Gate 7 has not started.


### Live manifest field-type and integrity verification — 2026-12-28

- GitHub Actions run #249 tested commit `9067d86fe9d3a08faed2792a71e5a0e57432504b`: **success**. Run: https://github.com/askarne/anime-picker/actions/runs/52236474634
- Python **3.14.10**; full regression suite: **146 passed in 0.45s**.
- Live read-only provider smoke: **5/5 operations passed** (NekoBT search/detail, TsukiHime search/detail, SeaDex lookup).
- The smoke now validates manifest fields rather than only their presence:
  - NekoBT: all 12 detail file entries have a path/name, positive integer length, non-negative integer offset, and contiguous offsets; sum of file lengths equals both detail and search `filesize`: **6,107,202,578 bytes**.
  - TsukiHime: all 28 detail file entries have a filename and positive integer size; returned count matches declared `filecount`; sum of file sizes equals both detail and search `totalsize`: **8,423,228,390 bytes**.
  - SeaDex: observed `isBest` and `dualAudio` values are booleans when present; each observed file has a non-empty name and positive integer length. The lookup returned one matching entry, two expanded torrent records, and ten files per observed torrent.
- Latest sanitized live evidence artifact: `gate6-live-provider-evidence`, artifact ID `18024474917`. It records validated counts and byte sums, and field names only; no raw provider payload, magnet, hash, or download URL is retained.
- JUnit artifact: `gate6-regression-junit`, artifact ID `18025379789`.
- This validates the observed sample manifests' count/size/offset integrity at run time. It does not prove episode/season/type mapping, because provider file names and IDs still require Gate 5 resolver confirmation; nor does it prove all possible provider response variants.
- Gate 6 remains in progress; PR #1 remains Draft and unmerged.


## Gate 6 current verification — 2026-12-28

This section supersedes older statements above that say live provider smoke was not run.

- Current implementation branch: `gate6/release-discovery-ranking`.
- Gate 6 full regression suite: **152 passed** on Python 3.14.10 (run #277; 0.30s).
- PR regression run #278 also passed.
- Live read-only provider smoke: **6/6 operations passed** in both runs:
  - NekoBT search HTTP 200, 2 rows.
  - TsukiHime search HTTP 200, 2 rows.
  - NekoBT detail HTTP 200, 12 files; manifest bytes validated.
  - TsukiHime S01 detail HTTP 200, 28 files; count and byte sum validated.
  - TsukiHime S02 detail ID 26062 HTTP 200, 10 files; S02E01..S02E10 and byte sum 3,206,426,111 validated.
  - SeaDex lookup HTTP 200, one entry, expanded torrent metadata inspected.
- Push CI: https://github.com/askarne/anime-picker/actions/runs/52238257494
- Pull Request CI: https://github.com/askarne/anime-picker/actions/runs/52238263494
- Batch manifest bridge now invokes Gate 5 EpisodeResolver only for explicit SxxEyy filename tokens and supplied verified EpisodeBinding records. OP/ED remain unbound. It does not infer mapping from provider media_episode_ids order.
- A raw-regex escaping defect in the bridge was fixed; the regression tests now pass.
- The live smoke verifies source response shape and manifest integrity. It does not prove AniDB crosswalk correctness or fully bind the live manifests into Gate 5 resolver.
- Frieren AniList season identities and both AniDB crosswalks are now VERIFIED against official AniDB HTTP XML: S01 (AniDB 17617 ↔ MAL 52991 ↔ AniList 154587, 28 regular episodes) and S02 (AniDB 18886 ↔ MAL 59978 ↔ AniList 182255, 10 regular episodes). Actual AniDB episode IDs are preserved in `tests/fixtures/anidb/frieren_official_crosswalk_bindings.json`; see the official live verification record appended below.
- Gate 6 remains IN PROGRESS. Gate 7/8 have not started. PR #1 remains Draft/open/unmerged.


### Frieren S02 resolver contract regression — 2026-12-28

- Added a synthetic AniDB XML contract fixture for AniDB record ID 18886 with exact MAL resource ID 59978 and AniList candidate ID 182255.
- Added an end-to-end contract test through `map_from_anidb_xml`, `EpisodeResolver`, and `resolve_batch_manifest`.
- The test resolves S02E01..S02E10 only when explicit season-2 EpisodeBinding records are supplied; OP3/ED3 remain non-episode extras. A mismatched MAL ID is rejected.
- The fixture's AniDB episode IDs (880001..880010) are synthetic test IDs, not real AniDB episode identifiers.
- CI on code commit `c1377ff2b61e11c6475410b50e12b2037c023e3b`:
  - Push run #296: **153 passed in 0.57s**, Python 3.14.10; live smoke 6/6.
  - PR run #297: **success**, same test suite and live smoke.
  - https://github.com/askarne/anime-picker/actions/runs/52239858775
  - https://github.com/askarne/anime-picker/actions/runs/52239864841
- This is a synthetic adapter/resolver contract test, not proof of the current live AniDB record or actual AniDB episode IDs. Production crosswalk remains provisional until the official AniDB XML response is verified.


### Latest Gate 6 regression and SeaDex entry metadata — 2026-12-28

- SeaDex adapter now preserves entry-level `theoreticalBest`, `incomplete`, and `notes` independently from torrent-level BEST/ALT state. Invalid optional field types are rejected as `INVALID_SCHEMA`.
- Tests cover the official UI distinction between an entry-level Unmuxed/Best card and actual torrent records, without fabricating a downloadable release.
- Push run #313: SUCCESS; Python 3.14.10; **157 passed in 0.56s**; live provider smoke **6/6**.
- PR run #314: SUCCESS; Python 3.14.10; **157 passed in 0.53s**; live provider smoke **6/6**.
- Both runs test code commit `8ee98b8da0862051abb8a7764e167f3f1bcc79ac`.
- The synthetic SeaDex test does not claim that live Frieren entry metadata contains theoreticalBest or incomplete.
- Remaining Gate 6 work: broader optional-field/type schema review across additional representative production records. Official AniDB crosswalk and representative live-manifest EpisodeResolver integration are now PASS. PR #1 remains Draft/open/unmerged; Gate 7/8 have not started.


### Optional official AniDB live crosswalk probe — 2026-12-28

- Added a read-only GitHub Actions job for official AniDB HTTP XML verification of the candidate S01/S02 AniDB↔MAL↔AniList crosswalks.
- The job checks exact AniDB AID, TV Series type, exact MAL resource type 2 identifier, full regular episode numbering, and unique AniDB episode IDs; on successful verification it emits a sanitized artifact containing real `EpisodeBinding` rows.
- The workflow code is active and passed CI validation. In Push #321 and PR #322, the AniDB job completed as **SKIPPED** because repository secrets `ANIDB_HTTP_CLIENT_NAME` and `ANIDB_HTTP_CLIENT_VERSION` are not configured. This is not an AniDB crosswalk pass.
- Historical note: the crosswalk was BLOCKED at the time of Push #321 / PR #322 because the AniDB job was skipped. This blocker was subsequently resolved by the official live verification recorded below.
- Push #321: 157 passed in 0.33s, live provider smoke 6/6. PR #322: 157 passed in 0.58s, live provider smoke 6/6.


### Official AniDB live crosswalk and episode-binding verification — 2026-12-28

- Root cause of the earlier XML parse failure: AniDB returned HTTP 200 with `Content-Type: text/xml`, but the body was gzip-compressed. The workflow used `urllib` and passed the compressed bytes directly to ElementTree. The workflow now decompresses gzip before XML parsing and records bounded, sanitized diagnostics.
- Official AniDB HTTP XML verification passed for both seasons:
  - S01: AniDB AID 17617 ↔ MAL 52991 ↔ AniList 154587; exactly 28 regular episodes.
  - S02: AniDB AID 18886 ↔ MAL 59978 ↔ AniList 182255; exactly 10 regular episodes.
- Validation enforced exact requested AID, `TV Series`, exact MAL identifier under resource type 2, complete regular episode numbers, and unique AniDB episode IDs.
- Actual episode binding IDs are committed in `tests/fixtures/anidb/frieren_official_crosswalk_bindings.json`. This is a verified official-data snapshot, not the synthetic XML fixture; it contains 28 S01 and 10 S02 mappings.
- Push Run #334: SUCCESS on workflow commit `013a35adfa7afef99efe55d4f86969a069b9bb00`; Python 3.14.10 regression **157 passed in 0.35s**; live provider smoke **6/6**; official AniDB crosswalk **PASS**. Run: https://github.com/askarne/anime-picker/actions/runs/52248104910
- PR Run #336: SUCCESS on PR head `d4f10a8434683e1c79f806987f1f851fcbf95c19`; all three jobs passed (regression, provider smoke, AniDB crosswalk). Run: https://github.com/askarne/anime-picker/actions/runs/52248118960
- AniDB evidence artifacts were uploaded in both runs: Push artifact ID `18030082822`; PR artifact ID `18031610200`. The Push artifact was downloaded and its 38 binding rows inspected.
- The live AniDB job now has a verified crosswalk and real episode-ID evidence. This does not yet prove live provider filenames have been resolved end-to-end through Gate 5 using these IDs.
- Gate 6 remains IN PROGRESS pending representative live-manifest resolver integration and the remaining schema review. PR #1 remains Draft/open/unmerged. Gate 7/8 have not started.


### Live provider manifests resolved through Gate 5 — 2026-12-28

- Added CI job `live-manifest-episode-resolution`, dependent on both live provider smoke and official AniDB crosswalk verification.
- The provider evidence artifact now retains exact file paths, byte sizes, and available offsets (no magnets, hashes, or download URLs).
- The integration script consumes provider manifests and the official AniDB binding artifact from the same workflow run, constructs explicit `EpisodeBinding` values, and calls Gate 5 `EpisodeResolver` through Gate 6 `resolve_batch_manifest`.
- Live results:
  - NekoBT S02: **10/10 episodes RESOLVED** using actual AniDB episode IDs; OP3 and ED3 remain **2 NON_EPISODE_EXTRA**.
  - TsukiHime S01: **28/28 episodes RESOLVED**.
  - TsukiHime S02: **10/10 episodes RESOLVED**.
  - Total: **48/48 episode files resolved across 3 manifests**, with 2 NekoBT extras correctly left unbound.
- No mapping uses NekoBT `media_episode_ids` array position. Episode mapping uses explicit filename SxxEyy plus verified AniDB episode IDs.
- Push Run #343: all four jobs SUCCESS; Python 3.14.10 regression **157 passed in 0.55s**; live provider smoke **6/6**; official AniDB crosswalk PASS; live manifest resolver **3/3**. https://github.com/askarne/anime-picker/actions/runs/52248522531
- PR Run #344: all four jobs SUCCESS; regression **157 passed in 0.35s**; provider smoke **6/6**; AniDB crosswalk PASS; live manifest resolver **3/3**. https://github.com/askarne/anime-picker/actions/runs/52248532547
- Live resolver evidence artifacts: Push ID `18031515815`; PR ID `18030288018`. The Push artifact was downloaded and inspected; it contains the 10 NekoBT S02, 28 TsukiHime S01, and 10 TsukiHime S02 resolved AniDB episode IDs.
- Gate 6 remaining work is the broader optional-field/type schema review; UI/API integration and release hardening remain Gate 7/8. PR #1 remains Draft/open/unmerged.


## Gate 7 API rate-limit update — 2026-12-28

- Added in-process per-peer-IP fixed-window throttling for `/api/*`, default 60 requests per 60 seconds.
- Configuration: `ANIME_PICKER_RATE_LIMIT`, `ANIME_PICKER_RATE_WINDOW_SECONDS`.
- Returns HTTP 429 with `Retry-After` and quota headers. `/healthz` is excluded. Forwarded IP headers are ignored.
- Added API regression coverage for quota behavior and headers.
- Deployment notes explicitly retain reverse-proxy/distributed rate limiting as a production requirement; in-memory counters are process-local.
- CSP remains open pending externalization or nonce/hash-based treatment of inline UI assets.
- Awaiting CI on this commit; Gate 7 remains IN PROGRESS.


## Gate 7 browser automation — 2026-12-28

- Added Playwright Chromium browser smoke covering candidate lookup, explicit selection, search submission, result rendering, and DOM text-safety/XSS regression behavior.
- Added a dedicated GitHub Actions browser-smoke job. The browser test launches the real FastAPI app and exercises its HTTP endpoints with deterministic fake provider adapters; it verifies browser-to-API behavior but not live upstream provider connectivity.
- CI has been configured; acceptance remains pending until the browser job and full workflow pass. Manual/live end-to-end validation remains open.


## Gate 7 verification update — Playwright and API throttling — 2026-12-28

- Added per-peer-IP API fixed-window throttling (default 60/60s) with 429/Retry-After and deterministic API regression coverage.
- Push Run #408: all five jobs SUCCESS; Python 3.14.10 **185 passed in 1.08s** (27 warnings); Playwright Chromium UI smoke PASS; live provider smoke, official AniDB crosswalk, and live manifest resolver PASS.
- PR Run #409: all five jobs SUCCESS, including Playwright browser smoke and all existing live/regression jobs.
- Browser automation launches the real FastAPI app and uses its actual HTTP endpoints with deterministic fake adapters; it proves browser-to-API integration and DOM safety but not live upstream provider connectivity. Manual browser review remains pending.
- API limiter is in-process and per worker; reverse-proxy/distributed throttling remains a production requirement. CSP and trusted-host/proxy deployment review remain open. Gate 7 is IN PROGRESS.


## Gate 7 CSP update — 2026-12-28 (verification pending)

- Externalized the UI CSS and JavaScript to `static/app.css` and `static/app.js`; no inline style/script blocks remain in index.html.
- Added a restrictive same-origin Content-Security-Policy with no `unsafe-inline` or `unsafe-eval`.
- Added tests for external asset delivery and CSP headers; Playwright smoke now serves the external asset paths.
- Application-level CSP is implemented. Production reverse-proxy behavior, trusted-host/proxy configuration, and deployment-specific security review remain open. CI for this change is pending.


## Gate 7 trusted-host hardening — 2026-12-28 (CI pending)

- Added Starlette TrustedHostMiddleware with configurable exact host allowlist through `ANIME_PICKER_ALLOWED_HOSTS`.
- Local default allows localhost, 127.0.0.1, and TestClient's testserver host. Empty allowlist fails application startup.
- Added a regression test proving untrusted Host values are rejected and an allowed local host is accepted.
- Added `ANIME_PICKER_ALLOWED_HOSTS` to `.env.example` and documented production configuration. CI is pending; Gate 7 remains IN PROGRESS.


## Playwright integration scope correction — 2026-12-28

- The browser smoke now starts the actual FastAPI application in-process and drives its HTTP endpoints from Chromium. AniList, NekoBT, TsukiHime, and SeaDex are deterministic fake adapters for this test.
- This is a real browser-to-FastAPI integration test with mocked upstream provider boundaries, not an API-response stub. Live upstream provider smoke remains a separate CI job.


## Latest Gate 7 verification — 2026-12-28

- PR #2 exact head `8aed4cf7732bd7a5617ee37ac0f44c35fc192b87`; Run #468 all five jobs SUCCESS.
- Regression: **187 passed in 0.85s**, 31 warnings, Python 3.14.10.
- Wheel package contains `static/index.html`, `static/app.css`, and `static/app.js`.
- Playwright Chromium PASS against the actual FastAPI app and HTTP endpoints, with deterministic fake provider adapters; CSP and XSS-safe DOM checks passed.
- Live provider smoke, official AniDB crosswalk, and live manifest EpisodeResolver all PASS.
- G7-01 through G7-10 have current CI evidence. G7-11 remains PARTIAL because the browser journey does not yet use live upstream adapters and manual cross-browser review is outstanding. G7-12 remains PARTIAL because production proxy/multi-worker/observability/privacy validation is not done.
- Gate 7 remains IN PROGRESS; PR #2 remains Draft/open/unmerged; PR #1 remains Draft/open/unmerged. Gate 8 has not started.


## Live-upstream browser journey — 2026-12-28 (CI pending)

- Added a second Playwright job that starts the real FastAPI application with its actual upstream adapters and drives AniList candidate selection plus NekoBT/TsukiHime search in Chromium.
- This complements the deterministic fake-adapter browser regression and the separate live provider contract smoke; it joins the real UI, backend, and upstream providers in one request journey.
- It checks that both provider status records reach the browser, no magnet URI is rendered, and no page errors occur.
- The new live browser job has not yet passed CI. G7-11 remains PARTIAL pending its result and stability review.


## Live-upstream browser E2E — PASS checkpoint

- Push Run #485 and PR Run #486 both passed `live-browser-smoke`: Chromium drove the real FastAPI app through AniList candidate selection and real NekoBT/TsukiHime search; provider statuses appeared in the browser, no magnet URI was rendered, and no page errors occurred.
- The same runs passed deterministic browser smoke, live provider smoke, and official AniDB crosswalk. Push #485 regression: **188 passed in 1.06s**, 33 warnings; wheel packaging PASS.
- G7-11 is now PASS for automated live browser/API integration. Manual cross-browser visual review remains a follow-up.
- The dependent live-manifest EpisodeResolver jobs also completed SUCCESS in both runs: NekoBT S02 10/10 with 2 extras; TsukiHime S01 28/28; TsukiHime S02 10/10.
- G7-12 remains PARTIAL: production proxy/TLS, multi-worker distributed throttling, observability, privacy/retention, and provider-terms validation remain outstanding.


## Per-process capacity and cache guardrails — CI pending

- Added a non-blocking semaphore limiting concurrent `/api/search` work to 4 requests per process by default; saturated requests receive HTTP 503 with `Retry-After: 2`.
- Added `ANIME_PICKER_SEARCH_MAX_CONCURRENCY` to .env.example and deployment documentation.
- API responses now send `Cache-Control: no-store`.
- Added a concurrency regression test using two simultaneous TestClient requests and a no-store header assertion. CI must pass before this change is accepted.
- Multi-worker admission control and reverse-proxy rate limiting remain production requirements.


## Capacity guardrails — CI PASS

- Push Run #521 and PR Run #522 both completed all six jobs successfully.
- Python 3.14.10 regression: 189 passed, 35 warnings (0.99s on Push; 1.16s on PR).
- The concurrency test verifies that the first search request completes and an overlapping request is rejected with HTTP 503, `Retry-After: 2`, CSP, and `Cache-Control: no-store`.
- Deterministic browser smoke, live-upstream browser smoke, live provider smoke, AniDB crosswalk, and live manifest EpisodeResolver also passed in both runs.
- Per-process guardrails are CI-verified. Shared multi-worker admission control, reverse-proxy/TLS/forwarded-header behavior, observability, privacy/retention, and provider terms still require production review.
- Gate 7 remains IN PROGRESS; Gate 8 has not started.


## AniList-scoped native provider lookup — 2026-12-28 (local verification pending)

- NekoBT adapter now resolves media_id through /api/v1/media/resolve?id=anilist-{id} and accepts it only when the returned anilist_id exactly matches the selected AniList ID.
- TsukiHime adapter now resolves its numeric anime ID through /v1/animes/anilist/{id} and validates the response's anilist field before accepting id.
- /api/search resolves both provider-native IDs before torrent search. Each provider is searched only when its mapping is confirmed; mapping failure suppresses that provider's unscoped search and reports it as UNAVAILABLE.
- NekoBT receives the resolved media_id; TsukiHime receives the resolved anime_id. Existing downstream AniList identity verification remains mandatory before ranking.
- Provider query term selection now chooses a compact informative title token (for the observed Frieren case, Frieren) to avoid full-title suffix matching misses. The native provider ID filter remains the scope boundary.
- Added adapter tests for both resolver response shapes and mismatched-ID rejection; added API tests for provider option scoping, fail-closed behavior, and title-token selection.
- The updated source is on gate7/ui-integration; the existing Draft PR #2 remains open and unmerged.
- CI status checks have not yet appeared for the connector-authored commits. The local Python 3.14.10 regression suite and live browser/provider journey must be run after pulling the branch before this change is accepted.
- Important: provider ID resolution failures intentionally do not trigger broad title-only searches. No ranking or identity-verification threshold was relaxed.


### Provider query token script correction — 2026-12-28

- Live diagnostics confirmed both upstream provider endpoints return Frieren S02 releases when queried with the resolved native IDs and the Latin query token Frieren.
- The prior token extractor used a Unicode character class, allowing the Japanese native title to contribute a long token that could outrank the Latin/Romaji search term. This caused a mismatch with provider search behavior despite correct provider-native ID scoping.
- Updated provider query token extraction to ASCII alphanumeric tokens. Provider-native ID filters remain mandatory, and exact AniList identity verification remains unchanged.
- Extended the Frieren API regression fixture with the Japanese native title so the expected provider query remains Frieren.
- Local regression and live API verification are pending after pulling this commit. No PR was merged and no identity/ranking safeguards were relaxed.


## Gate 7 provider diagnostics and exact-BTIH manifest enrichment — 2026-12-28

- Provider diagnostics now distinguish operational failures (RATE_LIMITED, AUTH_REQUIRED, UNAVAILABLE, INVALID_SCHEMA, ERROR) from PARTIAL results. PARTIAL remains visible in provider status and is exposed through `provider_partial_present`; it no longer sets `provider_failure_present` by itself.
- Cross-provider manifest promotion is restricted to duplicate records with the same canonical BTIH and no known metadata conflicts. The target and source must both be batch releases with matching positive aggregate size, season, and episode type; the source manifest must have non-empty paths, positive file sizes, a byte sum equal to the release size, a matching declared file count when present, and contiguous offsets when offsets are supplied.
- Manifest metadata is copied without inventing file paths, episode numbers, or mappings. Hashless records are not cross-enriched. Incomplete manifests remain unavailable and continue to be rejected by the ranking integrity checks.
- Added regression tests for PARTIAL versus operational failure diagnostics, valid exact-BTIH manifest promotion, incomplete manifest rejection, and no hashless promotion. The hashless case remains two separate records because the manifest participates in the exact metadata fingerprint.
- Changes are on `gate7/ui-integration`; PR #2 remains Draft/open/unmerged. CI verification for the final branch head is pending.
