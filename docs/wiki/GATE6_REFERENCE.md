# Anime Picker — Gate 6 Knowledge Wiki & Engineering Reference

> **Snapshot:** 2026-12-28  
> **Project:** Anime Picker V7  
> **Current gate:** Gate 6 — Release Discovery & Ranking  
> **Repository:** `askarne/anime-picker`  
> **Working branch:** `gate6/release-discovery-ranking`  
> **Pull request:** [#1 — Gate 6](https://github.com/askarne/anime-picker/pull/1)  
> **Status:** Reference page; Gate 6 is still in progress. This page does not approve or merge the PR.

## 0. Purpose, scope, and evidence rules

This page consolidates the technical reference package, the engineering audit, the Gate 6 implementation/CI record, and the sanitized provider samples supplied during the project conversation. It is intended to be the durable lookup point before further Gate 6 work.

Evidence labels used here:

- **[Official documentation]** — described by the provider's public documentation as reviewed in the supplied documentation snapshot.
- **[User-supplied live sample]** — JSON or response content supplied by the project owner in this conversation. It is evidence of the supplied payload, not a guarantee of future provider behavior.
- **[Repository/CI record]** — code, PR metadata, or workflow result recorded in GitHub.
- **[Engineering finding]** — a finding from the supplied 2026-12-27 audit or tests.
- **[Inference / not contract]** — a plausible interpretation that must not be promoted into a schema guarantee without further evidence.

Do not silently convert an inference into a provider contract. Preserve unknown values as unknown. Never commit API keys, session cookies, private user data, magnet URIs, or private download URLs into fixtures or documentation.

---

## 1. Project roadmap and current state

| Gate | Scope | State |
|---|---|---|
| Gate 1 | SeaDex | Complete (project status) |
| Gate 2 | AniList | Complete (project status) |
| Gate 3 | Identity Resolver | Complete (project status) |
| Gate 4 | AniDB Adapter | Complete (project status) |
| Gate 5 | Episode Resolver | Complete (project status) |
| Gate 6 | Release Discovery & Ranking | **In progress** |
| Gate 7 | UI & Integration | Not started; blocked on Gate 6 acceptance |
| Gate 8 | Regression & Release | Not started; follows Gate 7 |

The project owner previously reported a pre-Gate-6 baseline of **77/77 tests passing** on Python 3.14.10 in 0.56 seconds. This is a historical baseline, not the current Gate 6 result.

### Gate 6 implementation scope

The current PR records these implemented capabilities:

1. Strict target-anime identity eligibility; missing identity is not a wildcard.
2. Conservative BTIH normalization for 40-character hexadecimal and 32-character Base32 forms, plus magnet/hash consistency checks.
3. Provider-independent hashless fingerprint deduplication where safe, with provenance retained.
4. Cross-provider provenance retention, including source URLs and provider IDs.
5. SeaDex designation preservation through duplicate merging and conflict diagnostics.
6. WEB-only smallest-per-episode ranking keyed by season, episode type, episode number, and explicit absolute number.
7. Blu-ray batch winner selection only for complete, positive-sized, single-season manifests whose files have Episode Resolver-confirmed episode/type mappings.
8. NekoBT and TsukiHime batch candidates without manifests request documented detail endpoints.
9. File lengths normalized as bytes; provider detail failures remain visible as PARTIAL results.
10. Exact-BTIH SeaDex enrichment scoped to an already-confirmed anime identity. No title-only or private-hash joins.
11. SeaDex file manifests remain resolver-unconfirmed until Gate 5 binding.
12. Gate 5 EpisodeKey binding helpers for single releases and batch files; non-finite confidence is rejected atomically.
13. SearchOrchestrator routes provider-specific credentials/options only to the named adapter and rejects unknown option targets.
14. Provider diagnostics, rejection counts, batch diagnostics, deduplication conflicts, and Python 3.14.10 regression workflow.

### Current PR state [Repository/CI record]

- PR #1 is **open, draft, and not merged**.
- Base: `main`.
- Head branch: `gate6/release-discovery-ranking`.
- PR head at this wiki snapshot: `cdf4cc31e2ba00f18e0ff6af14d9904bde7b5845`.
- The PR body says Gate 6 remains in progress.
- Do not merge, close, mark ready, or start Gate 7 before explicit Gate 6 acceptance.

---

## 2. Gate 6 data model and invariants

### 2.1 Identity boundary

A release must not become eligible merely because its title resembles the target anime. Eligibility must be based on a confirmed anime identity and the appropriate season/episode scope.

Keep IDs namespaced:

- AniList ID
- AniDB ID
- MAL ID
- Kitsu ID
- SeaDex AniList ID (`alID`)
- TsukiHime anime ID
- NekoBT media ID

These are not interchangeable integers. Store them as namespace/value pairs or explicit typed fields.

### 2.2 BTIH and deduplication

- Accept canonical 40-character hexadecimal BTIH.
- Accept 32-character Base32 BTIH and normalize to the same canonical byte/hash representation.
- Extract BTIH from a magnet only when the value is valid.
- If explicit hash and magnet hash disagree, record a conflict; do not silently choose one.
- A provider page ID is not an infohash.
- Do not invent a hash for hashless releases. Fingerprint deduplication must remain conservative and retain source provenance.
- Duplicate merging must not erase distinct provider IDs, source URLs, or conflicting SeaDex designations.

### 2.3 Episode and season isolation

Episode number alone is never a sufficient grouping key.

The relevant identity dimensions include:

- confirmed anime identity;
- season or cour scope where known;
- episode type (TV, Special, OVA, Movie, etc.);
- regular episode number;
- explicit absolute episode number where available;
- resolver evidence and confidence.

A release for S01E01 must never be merged into the S02E01 pool. Two different anime with episode number 1 must remain isolated.

### 2.4 WEB ranking

`smallest_web_per_episode` must contain WEB releases only. If no eligible WEB candidate exists for an episode, the result should be empty for that episode; a non-WEB fallback must not be mislabeled as WEB.

### 2.5 Blu-ray batch eligibility

A batch may compete for the smallest Blu-ray batch only when all required conditions are satisfied:

- file manifest is present;
- file sizes are positive and normalized to bytes;
- manifest is complete and internally consistent;
- all included episode files are mapped by the Episode Resolver;
- episode/type mappings have accepted confidence;
- batch is single-season and not ambiguous across works/seasons;
- non-episode files such as OP/ED are not counted as episodes;
- the batch is not accepted on filename inference alone when resolver confirmation is required.

Unknown season, unknown episode, or unknown mapping must remain unknown. Do not default to S01 or fabricate a 12-episode count.

### 2.6 SeaDex enrichment

- Join by exact BTIH only after target anime identity is confirmed.
- Never join by title alone.
- Do not use private hashes as a cross-provider join key.
- Preserve the distinction between Best, Alt, and Unmuxed (and any other source states).
- Conflicting SeaDex states must be surfaced as diagnostics rather than arbitrarily resolved.
- SeaDex's editorial Best designation is not equivalent to smallest file size.
- A SeaDex torrent-level designation does not automatically confirm its file-to-episode manifest mapping.

---

## 3. Provider reference — TsukiHime

**Official documentation:** https://tsukihime.org/api-docs  
**Redoc:** https://api.tsukihime.org/redoc  
**Base URL:** `https://api.tsukihime.org`  
**API prefix:** `/v1`

### 3.1 Documented API behavior [Official documentation]

- Read endpoints are documented as not requiring an API key.
- Search endpoint: `GET /v1/search/torrents`.
- Detail endpoint: `GET /v1/torrents/{torrent_id}`.
- Search supports `q`, `limit`, `offset`, and optional filters including `anime_id`, `group_id`, audio language, subtitle language, and category.
- List envelopes commonly contain `total`, `start`, `limit`, `error`, and `results[]`.
- Pagination uses `limit` and `offset`; do not assume requested and returned limits are always identical.
- Documented torrent lookup routes include BTIH and provider-specific IDs.
- Detail records may include torrent metadata, anime/group metadata, file records, and tracker statistics.
- The documentation snapshot reports a nominal rate limit around 200 requests/minute/IP; honor 429 and `Retry-After`.

### 3.2 User-supplied search sample

Request:
`https://api.tsukihime.org/v1/search/torrents?q=Frieren&limit=2&offset=0`

Two supplied results:

| Field | Result A | Result B |
|---|---|---|
| Torrent ID | `26487` | `26062` |
| Release scope | S01 Blu-ray | S02 Blu-ray |
| BTIH | `05bd3a45348e1338117e89cf1e25fd76b7a30de3` | `dfcc5849a341debc8837abc29533e46e89632eab` |
| Total size | `8423228390` bytes | `3206420611` bytes |
| File count | 28 | 10 |
| TsukiHime anime ID | 19 | 284 |

**Interpretation:** these are separate season records and distinct BTIH values. Do not merge them merely because both match the search string “Frieren”.

### 3.3 User-supplied detail sample for torrent 26487

Request:
`https://api.tsukihime.org/v1/torrents/26487`

The supplied response excerpt established:

- Detail payload contains a `files[]` array.
- File fields include `id`, `state`, `filename`, `size`, `vidframes`, `links_audio`, `links`, `attachments`, `crc32`, `md5`, `sha1`, `ed2k`, `audiolangs`, and `sublangs`.
- Episode number can be visible in a filename such as `S01E01`; `episode_no` was null at torrent level in the supplied sample.
- Anime metadata included AniList `154587`, MAL `52991`, AniDB `17617`, and `total_episodes=28`.
- BTIH belongs to the torrent/release record; it is not required on every individual file.
- The supplied file listing was partial, despite `filecount=28`; do not treat the excerpt as a complete manifest.

**Adapter implication:** preserve torrent-level identity/hash separately from file-level metadata. Parse episode hints as evidence, not as a substitute for resolver binding.

---

## 4. Provider reference — NekoBT

**Official JSON API documentation:** https://wiki.nekobt.to/technical-details/json/  
**Base URL:** `https://nekobt.to/api/v1`

### 4.1 Documented behavior [Official documentation]

- Search endpoint: `GET /torrents/search`.
- Detail endpoint: `GET /torrents/{id}`.
- Search supports query and pagination; documented filters include media, batch, group, language, and release flags.
- Correct sorting parameter is `sort_by`, not `sort`; documented values include `best`, `latest`, `oldest`, `seeders`, and `filesize`.
- `/torrents/search`, `/media/search`, and `/media/resolve` are documented as Auth Optional in the reviewed docs. Other endpoints may require the `ssid` cookie.
- For authenticated endpoints, prefer `Cookie: ssid=<API_KEY>`; never expose credentials in browser URLs, query strings, source control, or logs.
- Validation errors may return 400 with `message` and `validate_errors[]`.
- 429 may be JSON with `retry_after` or HTML from Cloudflare with `Retry-After`; use backoff and respect the server-provided delay.
- Do not assume numeric meanings for enumerated values such as `video_codec` or `video_type` without a documented enum mapping.

### 4.2 User-supplied search sample — Frieren S02

Request:
`https://nekobt.to/api/v1/torrents/search?query=Frieren&limit=2`

Two supplied results:

| Field | Result A | Result B |
|---|---|---|
| NekoBT ID | `13161015825677` | `13025142971655` |
| Title group | `[Ironclad]` | `[kikuri]` |
| Release scope | Frieren S02 BD 1080p AV1 | Frieren S02 BD 1080p HEVC |
| BTIH | `07a748304e430ed0367e293cab7c3f0d8d89175e` | `9332c4162a148bf47c25dc77fba8cd6c731da9e7` |
| File size | `6107202578` bytes | `24604413620` bytes |
| Media ID | `s462` | `s462` |
| Media episode IDs | 10 IDs | Same 10 IDs |
| Batch | true | true |
| Seeders | 31 | 36 |
| Leechers | 0 | 0 |
| Completed | 1447 | 699 |

Both results include the same ten media episode IDs: `12020`, `52734` through `52742`. Both are distinct torrents with distinct BTIH values. The matching media ID and episode ID set indicate common media scope, not duplicate torrent identity.

Other supplied metadata included `video_codec`, `video_type`, `audio_lang`, `sub_lang`, `fsub_lang`, `otl`, `hardsub`, `mtl`, `level`, `category`, uploader, and description. Preserve raw source values; do not invent enum labels.

### 4.3 NekoBT media identity map in the supplied sample

The supplied payload's media/entry data contained:

| Season marker in payload | AniList ID | Meaning in sample |
|---|---:|---|
| `season=0` | `170068` | ONA / side-story entry, 12 episodes |
| `season=1` | `154587` | Original series, 28 episodes |
| `season=2` | `182255` | Second season, 10 episodes |
| `season=3` | `209939` | Third season, 12 episodes, not yet released in sample |

Other supplied cross IDs:

- `170068` / MAL `56885`
- `154587` / MAL `52991` / AniDB `17617`
- `182255` / MAL `59978` / AniDB `18886`
- `209939` / MAL `63816` / AniDB `19977`

The top-level `recommended_media` pointed at AniList `154587` (the original season), while the torrent's explicit `anilist_id` was `182255` for S02. Therefore **do not use `recommended_media` alone to assign the torrent's season**.

The ten `media_episode_ids` appear consistent with S02 AniList `182255` episodes 1–10 in the supplied example. This is an observed consistency, not a formal ordering contract. The payload did not explicitly pair each media episode ID with a filename; do not map by array order unless provider documentation explicitly guarantees that relation.

### 4.4 User-supplied detail sample — NekoBT torrent 13161015825677

Request:
`https://nekobt.to/api/v1/torrents/13161015825677`

Confirmed fields and observations:

**Torrent identity**
- `anilist_id=182255`, `anilist_ids=[182255]`.
- `media_id=s462`.
- `media_episode_ids` contains ten IDs: `12020`, `52734` … `52742`.
- `batch=true`.
- `infohash=07a748304e430ed0367e293cab7c3f0d8d89175e` (40-character hex).
- `filesize="6107202578"`.

**File manifest**
- `files[]` contains 12 files: one OP3, one ED3, and episode files S02E01 through S02E10.
- Each file contains `path`, `name`, `length`, and `offset`.
- The ten episode filenames explicitly identify S02E01–S02E10; OP/ED must not be counted as episodes.
- Sum of the 12 file lengths is exactly `6,107,202,578` bytes, matching torrent-level `filesize`.
- Supplied offsets are cumulative with no visible gaps.
- This is a strong fixture candidate for manifest size/offset validation.

**MediaInfo**
- `mediainfo` is a long text field describing one file only: S02E01. It is not a per-file MediaInfo map.
- That file reports AV1 1080p 10-bit, Opus audio tracks, and ASS subtitle tracks; the sample included Arabic among the subtitle languages.
- Do not infer that every file in the batch has identical audio/subtitle tracks from this single-file MediaInfo.
- Torrent-level `audio_lang`, `sub_lang`, and `fsub_lang` are release-level claims, not proof that each individual file contains each listed language.
- `video_codec=3` and `video_type=12` must remain raw numeric values until documented enum definitions are available.

**Sensitive fields**
- The original response also contained magnet/private-magnet fields. They are intentionally omitted from this wiki and must not be copied into fixtures.

### 4.5 NekoBT adapter acceptance cases

1. Search succeeds without API key for documented Auth Optional endpoints.
2. Detail lookup parses the exact torrent ID and preserves raw upstream fields needed by the normalized model.
3. Search sends `sort_by`, not `sort`.
4. Detail manifest parser validates positive lengths, offsets, and aggregate size.
5. OP/ED/extras are not classified as episode files.
6. NekoBT file offsets are retained as optional nonnegative byte offsets; invalid, boolean, or fractional offsets remain unknown.
6. Episode filenames provide hints only; Gate 5 binding remains authoritative where required.
7. `media_episode_ids` are preserved as source identifiers but not assigned to files by assumed array order.
8. The explicit torrent `anilist_id` wins over a generic recommended-media field for torrent identity, subject to resolver policy.
9. Numeric enums remain raw unless source definitions are verified.
10. 400/401/429/provider HTML errors remain distinguishable from empty search results.

---

## 5. Cross-provider episode identity notes

The supplied Frieren examples demonstrate why title-level grouping is unsafe:

- TsukiHime S01 and S02 had separate torrent IDs, different TsukiHime anime IDs, and different BTIH values.
- NekoBT's S02 torrents explicitly used AniList `182255`, even though a recommended-media field pointed to the original AniList `154587`.
- NekoBT's two S02 releases shared the same media scope and episode-ID list but were separate torrents with different hashes and sizes.
- A single NekoBT batch manifest included OP/ED plus ten episode files; only the ten episode files belong in the episode mapping.
- MediaInfo described one file, not all files.
- Similar titles or shared franchise relations do not prove identical season identity.

**Required rule:** resolve anime identity and season before ranking; bind file-level episodes after parsing the manifest; keep torrent-level identity separate from file-level evidence.

---

## 6. Engineering audit — legacy versions v5.8.15 and v6.2.0

Source: `ANIME_PICKER_ENGINEERING_AUDIT_2026-12-27.md`, supplied with the project. The audit explicitly states that it was a read/execute diagnostic review and did not modify the original ZIP files.

### 6.1 Overall assessment

- v6.2.0 is the better architectural starting point because it separates models, classifier, ranking, providers, and metadata resolver.
- v6.2.0 was not ready for acceptance at audit time: it had confirmed NekoBT contract mismatches, season/identity grouping errors, specials classification errors, and security issues.
- v5.8.15 had more collection paths and batch expansion, but was largely a single-file implementation and had unsafe assumptions in classification and infohash extraction.
- Recommendation: do not merge the two versions directly. Keep v6's modular architecture and port only individually tested useful behavior from v5.

### 6.2 Critical/high security findings in v6

**SSRF through user-controlled RSS URL — critical**
- `app.py` accepted `nyaa_rss_url` from a query parameter.
- The value was selected without an allowlist and passed to an HTTP request.
- Required remediation: remove the public custom URL or use a strict HTTPS host allowlist; reject loopback/private/link-local targets; validate after DNS resolution and across redirects.

**NekoBT API key in URL — high**
- The frontend placed `nekobt_api_key` in `URLSearchParams`.
- The key was sent in request URLs and accepted by backend query parameters.
- Required remediation: never place secrets in URLs; use server-side secret handling and only send credentials to endpoints that require them. Public search should not require a key where docs say Auth Optional.

**XSS / HTML-JavaScript context confusion — high**
- Source-controlled `canonical_titles` were inserted into `innerHTML` without escaping.
- Some values were placed into inline event handlers after HTML escaping only; HTML escaping is not JavaScript-context escaping.
- Required remediation: remove inline handlers, use `addEventListener`, prefer `textContent`, and avoid constructing HTML from provider data.

### 6.3 Confirmed v6 functional findings

- NekoBT search incorrectly failed without a key despite Auth Optional docs.
- NekoBT adapter used `sort` rather than documented `sort_by`.
- Metadata resolver sent `media_id` or `anidb_id` to `/media/resolve`; documented contract uses `id` values such as `anidb-10376` or `anilist-20594`.
- NekoBT `media_episode_ids` and related source episode data were discarded instead of preserved.
- Ranking pools keyed only by episode number mixed S01E01 with S02E01 and even different anime.
- Generic episode regex could capture season number as episode number. Example: `Anime Season 2 Episode 03 WEB-DL` was parsed as episode 2 rather than 3.
- Specials could be inserted into seasons because the S-prefix test ran before SPECIAL detection.
- The smallest-WEB selector could fall back to a non-WEB release and mislabel it as WEB.
- SeaDex was represented as a boolean instead of retaining Best/Alt/Unmuxed semantics; no independent SeaDex adapter existed at audit time.

### 6.4 Confirmed v5 findings

- Nyaa page ID could be extracted as if it were a BTIH when no magnet hash existed; this produced invalid magnet hashes.
- Missing season defaulted to S01, erasing unknown state.
- A season-only filename could lead to a default 12-episode estimate without evidence.
- RAM cache had no capacity bound/complete expiry cleanup; cache status reporting was inconsistent.
- HTML scraping and Torznab XML parsing were brittle compared with documented JSON APIs.

### 6.5 Test and version consistency findings in the audit

- v6 `app.py` declared `6.2.0-guided-meta`, while README described `v6.0.0-live`.
- v6's old `test_app.py` imported `VERSION` and functions that no longer existed.
- v6 lacked a coherent unit test suite for parser, ranking, and provider adapters at audit time.
- v5 archive did not include a test suite.
- `compileall` succeeded for both codebases; v6's `unittest` run failed on stale imports.

---

## 7. Broader provider/source register

The supplied technical documentation package is a research snapshot dated 2026-12-27. Its source register distinguishes reviewed official documentation from links that were merely listed or not fully verified.

| Source | Intended role | Evidence/status in supplied register |
|---|---|---|
| TsukiHime | REST JSON, torrent/anime/group/episode index | API docs reviewed |
| NekoBT | Tracker JSON, media and torrent detail | JSON API docs reviewed |
| SeaDex | Best/Alt/Unmuxed editorial quality reference | About/API reviewed |
| AniList | GraphQL anime identity, aliases, relations, seasons | Docs/reference listed; rate-limit status separately checked in audit |
| AniDB | Aliases, episode numbering, relations | General wiki listed; detailed API pages still need targeted review |
| AnimeTosho original | RSS/JSON/archive | Shutdown information reviewed; new ingest stopped in May 2026 |
| TokyoTosho | RSS/HTML listing | Listed; no full OpenAPI contract |
| TokyoInsider | HTML/download pages | Listed; no confirmed public API contract |
| AniRena | RSS/API | Guide reviewed; account required for API per guide |
| Aniworks | Mapping standard | Mapping docs reviewed; API needs further verification |
| MAL / Jikan | Cross-reference metadata | Official MAL API reference and Jikan docs listed |
| Kitsu | Cross-reference metadata | Hummingbird JSON:API docs reviewed; kitsu.cloud docs are a distinct service/schema |
| AniSearch | Cross-reference | Automated docs access failed; do not guess endpoints |
| Tenrai | Possible source index | Third-party index only; not primary evidence |

### Important source separation

- `https://kitsu.io/api/edge` and `https://api-docs.kitsu.cloud/` must not be assumed to share one schema.
- AnimeTosho original and `feed.animetosho.net` / Anime Tosho NEW are distinct service identities; do not silently merge their provider records.
- The audit reported the original AnimeTosho stopped new ingest in 2026-05-09 and that its hosting was expected to end later in 2026. Treat it as archival unless a current source proves otherwise.
- Third-party indexes and GitHub integrations are not equivalent to official provider API specifications.

### Reference links

- TsukiHime API: https://tsukihime.org/api-docs
- NekoBT JSON API: https://wiki.nekobt.to/technical-details/json/
- SeaDex: https://seadex.moe/about/
- AniList GraphQL: https://docs.anilist.co/guide/graphql/
- AniList rate limits: https://docs.anilist.co/guide/rate-limiting
- AniDB wiki: https://wiki.anidb.net/Main_Page
- AnimeTosho shutdown: https://animetosho.org/about/shutdown2
- Aniworks mapping: https://aniworks.net/docs/mapping
- MAL API v2: https://myanimelist.net/apiconfig/references/api/v2
- Jikan: https://docs.api.jikan.moe/
- Kitsu docs: https://hummingbird-me.github.io/api-docs/
- AniSearch API docs: https://api.anisearch.com/docs/api_database.html

---

## 8. Architecture and engineering rules carried forward

The supplied master index and audit converge on these boundaries:

1. **Identity layer:** typed, namespaced IDs; never compare bare IDs across providers.
2. **Candidate resolver:** return multiple candidates with score and evidence; do not auto-select based on title similarity alone.
3. **Canonical media graph:** represent works, seasons, episodes, specials, movies, and franchise relations separately.
4. **Provider adapters:** one adapter per provider; validate schema, pagination, timeouts, rate limits, and error classes.
5. **Normalized entities:** keep Anime, Episode, Release/Torrent, File, and Group distinct.
6. **Episode resolver:** use source episode IDs and structured metadata before filename parsing; preserve confidence and evidence.
7. **Release classification:** regex is a fallback signal, not the source of truth.
8. **Ranking:** separate quality, availability, smallest WEB, smallest Blu-ray batch, and overall ranking. Do not conflate editorial quality with size.
9. **SeaDex adapter:** preserve exact Best/Alt/Unmuxed semantics.
10. **Cache/observability:** bounded TTL cache, provider-specific status, request IDs, retry diagnostics, schema version; never log secrets.
11. **Security:** SSRF defenses, no secrets in query strings, no inline JavaScript handlers, safe HTML rendering, bounded input lengths and concurrency.
12. **Unknown-state preservation:** never default unknown season/episode count to plausible values.

### Suggested normalized entities

- `AnimeIdentity`: namespace/value identifiers plus canonical title/aliases.
- `AnimeEntry`: season/cour/format/type and external IDs.
- `EpisodeKey`: anime identity + season scope + episode type + number scheme + number.
- `Release`: provider, provider ID, BTIH, title, batch flag, release-level metadata.
- `ReleaseFile`: path/name, byte length, offset, file-level hashes/media info, episode hints and resolver binding.
- `ProviderResult`: status (OK/PARTIAL/ERROR), items, diagnostics, retry metadata, schema version.
- `Provenance`: provider name, upstream ID, source URL, observed timestamp, raw evidence reference.

---

## 9. Gate 6 verification ledger

### Historical test/CI evidence

| Revision / run | Result | Notes |
|---|---|---|
| Pre-Gate-6 baseline | 77/77 | User-reported; Python 3.14.10; 0.56 s |
| `f08eeeb58280390df7f7f948c7e3b185a167d2bf` | 131 passed | Python 3.14.10; local/branch test record says 0.41 s |
| Push run #154 | Success | https://github.com/askarne/anime-picker/actions/runs/52220985493 |
| PR run #155 | Success | https://github.com/askarne/anime-picker/actions/runs/52220990794 |
| Docs commit `4f680d0aac0cbba07b3f10ddf90b9d71d19ffca0`, push run #161 | Success, 131 passed | Python 3.14.10; 0.43 s |
| Same docs commit, PR run #162 | Success, 131 passed | Python 3.14.10; 0.26 s on PR merge ref |
| Docs/acceptance-matrix head `cdf4cc31e2ba00f18e0ff6af14d9904bde7b5845` | Success; 139 passed in 0.45 s | Python 3.14.10; push run https://github.com/askarne/anime-picker/actions/runs/52232009667; PR run https://github.com/askarne/anime-picker/actions/runs/52232018582 |

### File-manifest offset handling added after this wiki snapshot

- `FileEntry` now carries optional `offset_bytes`.
- Provider normalization reads NekoBT `offset` (or normalized `offset_bytes`) only when it is a nonnegative integer; booleans, fractions, and negative values remain unknown.
- Ranked report file objects expose `offset_bytes` so downstream diagnostics can inspect the manifest without losing upstream layout information.
- Unit coverage was added for valid offsets, invalid offsets, and the NekoBT detail-endpoint enrichment path.
- The offset examples in those tests are synthetic. The full user-supplied production manifest is not committed as a raw fixture; magnet/private fields must remain excluded, and the exact per-file lengths should only be recorded from the original sanitized payload.

### Latest Gate 6 manifest and report-hardening regression [Repository/CI record]

- Latest PR head at this verification: `83b38052f43c7baec639cac02c85ec0e9c3cc52d`.
- Manifest validation now rejects a file-size sum that differs from the release aggregate size.
- When offsets are supplied, all files must have offsets and the offsets must be contiguous from byte zero in manifest order.
- Conventional OP/ED/NCOP/NCED and opening/ending/creditless assets are excluded from episode-resolution requirements, but remain included in total-size and offset integrity checks.
- Public report serialization now filters internal raw provider payloads. This prevents `magnet`, `private_magnet`, API-key-like fields, and other unreviewed upstream properties from leaking through the `provider_ids` report object. Safe episode/media IDs and detail-enrichment flags remain available.
- Added adversarial tests for aggregate-size mismatch, discontinuous/partial offsets, OP/ED exclusion, and raw-provider-payload redaction.
- Pull Request CI: **success**, Python 3.14.10, **139 passed in 0.33s** — https://github.com/askarne/anime-picker/actions/runs/52231851595.
- Final documentation/acceptance-matrix commit `cdf4cc31e2ba00f18e0ff6af14d9904bde7b5845` also passed both push and PR workflows; PR run reports **139 passed in 0.45s** — https://github.com/askarne/anime-picker/actions/runs/52232018582; push run https://github.com/askarne/anime-picker/actions/runs/52232009667.
- Push CI: **success** — https://github.com/askarne/anime-picker/actions/runs/52231848347.

### Fixture provenance boundary

The PR body and implementation notes record:

- SeaDex fixtures are synthetic.
- NekoBT and TsukiHime fixtures in the code are inline mocks, not captured provider responses.
- The actual provider samples documented in Sections 3 and 4 were supplied later by the project owner in the conversation.
- Do not claim these samples are already committed as fixtures until repository inspection confirms it.
- Do not claim that CI ran against these new user-supplied samples until tests are added and the relevant workflow completes.

### Current acceptance blockers

1. Validate the sanitized, user-supplied NekoBT detail response as a committed fixture. Current manifest-integrity tests are synthetic; they are not a claim that the full raw provider response has been committed.
2. Add or extend TsukiHime detail fixture coverage for torrent-level versus file-level fields; retain the fact that the supplied file listing was partial.
3. Obtain live read-only provider status/schema evidence from a network environment that can reach NekoBT, TsukiHime, and SeaDex, or record the exact access limitation.
4. Keep production availability marked **NOT VERIFIED** until supported by live evidence.
5. Continue adversarial review for conflicting identities, ambiguous seasons, partial manifests, and provider schema drift.

The earlier direct read-only GET attempts from the inspection environment were rejected as inaccessible. This is an access-path limitation, not proof that the providers are down.

---

## 10. Immediate next engineering sequence

Proceed in this order; do not jump to Gate 7:

1. Inspect and sanitize the actual user-supplied NekoBT detail sample, excluding magnet/private fields, then commit it as a clearly attributed fixture if the complete payload is available.
2. Add TsukiHime detail tests that distinguish torrent-level metadata from file-level metadata and partial manifests.
3. Re-check SeaDex exact-BTIH matching and conflict diagnostics against representative sanitized payloads.
4. Run the complete Python 3.14.10 suite on the resulting PR head.
5. Record live-provider verification only if real read-only requests succeed; otherwise preserve NOT VERIFIED.
6. Present Gate 6 acceptance evidence to the project owner. Keep PR #1 draft and unmerged until approval.

---

## 11. Decision log / do-not-regress list

- Gate 1–5 are complete; current work is Gate 6.
- Gate 7 is blocked until Gate 6 acceptance.
- PR #1 must remain open and draft; do not merge into `main`.
- Do not treat missing identity as a wildcard.
- Do not merge seasons or anime by title or episode number alone.
- Do not interpret a provider page ID as BTIH.
- Do not default missing season to S01 or infer 12 episodes from a season marker.
- Do not count OP/ED as episodes.
- Do not infer every file's tracks from one file's MediaInfo.
- Do not infer media episode ID-to-file mapping from array order.
- Do not map undocumented numeric enums to labels.
- Do not treat a non-WEB fallback as smallest WEB.
- Do not collapse SeaDex Best/Alt/Unmuxed into one boolean.
- Do not commit magnets, private magnets, API keys, cookies, or private download links.
- Do not report live provider availability as verified without a successful live check.
- Do not report new fixture/test work as complete until it is actually committed and tested.

---

## 12. Original project reference artifacts

The following user-provided artifacts informed this page:

1. `anime-picker-v5.8.15-tested-fixes-and-demo.zip` — legacy single-file application snapshot.
2. `anime-picker-v6.2.0-guided-meta.zip` — modular application snapshot containing models, classifier, ranking, app, metadata resolver, provider adapters, and frontend.
3. `ANIME_PICKER_COMPLETE_TECHNICAL_DOCUMENTATION.zip` — 20-file technical reference package, including master index, source register, provider notes, normalization, ranking/episodes, and Python integration guidance.
4. `ANIME_PICKER_ENGINEERING_AUDIT_2026-12-27.md` — diagnostic review of v5/v6, security findings, source status, and architecture recommendations.

This wiki page is a consolidated project reference, not a replacement for the original source archives. If a future implementation decision depends on exact legacy code or a specific provider document statement, inspect the corresponding original artifact or official source rather than relying only on this summary.


### SeaDex identity-scope hardening (2026-12-28)

The SeaDex enrichment boundary now validates the lookup's AniList ID against the canonical confirmed identity key (`anilist:<id>`) before examining BTIH matches. If the IDs do not match, the function returns a diagnostic and applies no BEST/ALT state and no file manifest. A regression test covers a deliberately mismatched lookup with an otherwise identical BTIH. This supplements—not replaces—the exact-BTIH and release-identity checks.


### Declared file-count validation

The provider normalizer now retains the detail response's declared `filecount` / `file_count`. NekoBT and TsukiHime enrichments carry that count into the release manifest metadata. Batch eligibility rejects a manifest whose declared count differs from the number of returned entries, including the case where partial file sizes coincidentally sum to the aggregate release size. Invalid counts are explicitly rejected. This is independent of the existing aggregate-size and contiguous-offset checks, and does not grant Episode Resolver confidence.


Manifest declared-count verification (2026-12-28): Python 3.14.10 full suite **142 passed in 0.49s**, CI run #208 (https://github.com/askarne/anime-picker/actions/runs/52232869639). The tests prove count-mismatch rejection, including a partial manifest whose listed file sizes coincidentally equal the aggregate release size. Provider payloads remain mock/synthetic; live API status remains NOT VERIFIED.


End-to-end TsukiHime partial-manifest regression: the mocked search/detail adapter flow declares two files but returns one, with the returned file size intentionally equal to the release total. Gate 6 ranking rejects it as `incomplete_manifest_file_count` while preserving provider transport status as OK. Python 3.14.10: **143 passed in 0.29s**, CI run #216 (https://github.com/askarne/anime-picker/actions/runs/52233106805).


SeaDex duplicate exact-BTIH conflict handling: matching curation states can still coexist with inconsistent file manifests or aggregate sizes. In that case the curation state is retained but no arbitrary file manifest is attached, and a warning identifies the BTIH. If duplicate rows agree and only one supplies files, that manifest is used. Python 3.14.10 regression: **145 passed in 0.50s**, CI run #223 (https://github.com/askarne/anime-picker/actions/runs/52233255390).
