# Gate 6 — Release Discovery & Ranking

**Status:** Gate 6 acceptance complete (2026-12-28); Push #360 and PR #363 passed all four CI jobs, including 173 regression tests, live provider smoke, official AniDB crosswalk, and live manifest EpisodeResolver integration.
**Branch:** `gate6/release-discovery-ranking`
**Base:** `main` at `eca03851a40407e3e6d308d81fd1523791c201c5`

## 1. Purpose

Gate 6 consumes identity-resolved anime metadata and episode-resolved release candidates from Gates 1–5. It produces a deduplicated, season-safe release catalogue and explicit recommendations. It must not infer canonical anime identity from release titles.

## 2. Input contract

- Every candidate is normalized into the existing `Release` domain model.
- A release may enter the target anime report only when `release.anime_identity == requested anime_identity`. A missing identity is not a wildcard.
- Season, `EpisodeType`, episode number, and absolute episode number remain separate dimensions. Unknown values stay unknown.
- A batch is a container of files, not a single episode. File-level episode mappings must be retained and must not be flattened into a single episode bucket.
- SeaDex state remains a four-state value: `BEST`, `ALT`, `UNMUXED`, `NONE`. Missing metadata is `NONE`, never an inferred `UNMUXED`.

## 3. Required output groups

### 3.1 Smallest WEB per episode

- Only `ReleaseKind.WEB` candidates are eligible.
- Require exact target anime identity.
- Group by `EpisodeKey` dimensions: anime identity, season, episode type, and episode number; include absolute number only where the resolver explicitly uses that numbering scheme.
- Do not combine TV, SPECIAL, OVA, ONA, or MOVIE.
- If no WEB candidate exists for a key, omit that key. Never substitute Blu-ray or OTHER.

### 3.2 Smallest Blu-ray batch

- Only `ReleaseKind.BLURAY` and `is_batch == True` candidates are eligible.
- Require exact target anime identity and a known season.
- Reject a batch whose files span multiple seasons or whose season membership is unresolved.
- Compare raw byte sizes only after candidates pass these eligibility checks.
- Return the selected batch together with its file-level episode coverage and unresolved-file warnings.

### 3.3 Best overall

- Require exact target anime identity.
- Exclude zero/negative sizes and structurally invalid candidates.
- Ranking is a transparent lexicographic policy, not a hidden weighted score.
- Current implemented order is: SeaDex state (BEST → ALT → NONE → UNMUXED), release kind (BLURAY → WEB → OTHER), descending nonnegative seeder count, ascending raw byte size, then stable title/provider/hash tie-breakers.
- SeaDex `BEST` is a verified designation; `ALT` is a distinct alternative; `UNMUXED` is explicitly labelled as requiring processing and is not described as ready-to-play.
- Do not treat file size as a proxy for quality. It is a late tie-breaker after the current quality/source dimensions.
- Language, codec, resolution, subtitle quality, and user preferences are not yet ranking inputs unless represented by a future explicit, verified metadata contract.
- Preserve a machine-readable explanation of each ranking decision.

## 4. Deduplication

Apply deterministic deduplication before ranking:

1. A valid normalized BTIH info hash is the strongest torrent identity key.
2. If no valid hash exists, use a conservative fingerprint containing normalized title, provider-independent release metadata, size, season/type/episode coverage, and target identity.
3. Never merge records solely because their titles are similar.
4. Preserve all contributing provider names, source URLs, and provider-specific IDs as provenance on the surviving record.
5. Conflicting hashes, sizes, episode mappings, or identities must remain separate and produce a diagnostic warning.

## 5. Validation and warnings

The report must expose:
- providers queried and provider statuses;
- candidates received, rejected, and deduplicated;
- rejection reasons (identity mismatch, unknown identity, invalid size, season mismatch, type mismatch, incomplete batch mapping);
- unresolved episode/file counts;
- SeaDex metadata coverage and state;
- whether any source failed or returned a partial result;
- malformed numeric metadata rejection without crashing;
- duplicate/mislabelled provider identity handling without silently overwriting provider results.

No provider failure may silently become a successful empty catalogue.

## 6. Acceptance tests

Gate 6 is not complete until tests prove:

1. Missing or mismatched anime identity never enters recommendations.
2. Same episode number in different seasons remains isolated.
3. Same episode number across different anime identities remains isolated.
4. TV, SPECIAL, OVA, ONA, and MOVIE never collide.
5. WEB recommendations never fall back to Blu-ray/OTHER.
6. Smallest Blu-ray batch requires matching identity, known single season, and valid batch status.
7. Multi-season and unresolved batches are rejected from the single-season batch winner.
8. BEST, ALT, UNMUXED, and NONE remain distinguishable.
9. Deduplication collapses identical hashes across providers while preserving provenance.
10. Similar titles with different hashes are not merged solely by title.
11. Zero/invalid sizes cannot win.
12. Provider partial/error states remain visible in the report.
13. Every best-overall item includes a deterministic ranking explanation.
14. All Gate 1–5 regression tests remain green on Python 3.14.10.
15. Malformed sizes, batch file sizes, and seeder counts cannot crash ranking or win recommendations.
16. Unknown episode types do not create episode-specific winners.
17. Duplicate provider names are rejected and provider result-name mismatches are surfaced as invalid schema.
18. Hashless deduplication requires an exact fingerprint match and preserves provenance.

## 7. Current implementation review

The initial observations in earlier revisions of this specification are superseded by the current Gate 6 branch implementation:

- Exact identity filtering is applied before recommendations; missing identity is rejected.
- Episode pools use season/type/episode keys and preserve explicit absolute numbering.
- Smallest WEB is WEB-only and does not fall back to Blu-ray or OTHER.
- Blu-ray batch winners require a known season and a complete, same-season file manifest with positive file sizes and Episode Resolver-confirmed episode/type mappings.
- Best-overall output carries deterministic explanations and separate SeaDex states.
- Provider outcomes, rejection counts, deduplication conflicts, and source provenance are exposed.
- Deduplication retains a verified SeaDex designation when one duplicate lacks it, and reports conflicting verified designations.
- Provider-supplied file manifests are normalized without fabricating resolver confidence; batch eligibility requires a subsequent positive-confidence EpisodeKey binding.
- Ranking now rejects malformed numeric sizes, rejects invalid season/episode numbers, treats malformed seeder counts as zero for tie-breaking, and avoids creating episode winners from UNKNOWN episode types.
- The orchestrator rejects duplicate provider names and marks a provider result with a mismatched name as INVALID_SCHEMA rather than allowing a dictionary overwrite.

These statements describe code behavior, not live provider verification. CI for the latest hardening commits remains the acceptance gate.

### Provider detail and SeaDex integration

- NekoBT documents `GET /api/v1/torrents/{torrent_id}` as the JSON metadata endpoint; its detail payload includes `files` entries with `path` and byte-valued `length`. The provider adapter fetches this endpoint only for batch candidates that lack an inline manifest.
- TsukiHime documents `GET /v1/torrents/{torrent_id}` as the single-release detail endpoint; detail responses include the file list. The adapter uses it only for batch candidates missing file metadata.
- Detail requests are bounded to four concurrent requests per provider. A failed detail lookup does not discard search results; it marks the provider result PARTIAL and adds a diagnostic warning.
- SeaDex curation is attached to an existing Release only by exact canonical BTIH. No title/group/URL matching is allowed. Private/redacted hashes cannot be joined. Conflicting states for one hash are not applied.
- SeaDex file lists may enrich a matching release's descriptive manifest, but file episode confidence remains zero until Gate 5 resolves each file. SeaDex aggregate size is derived from validated file lengths only when no usable aggregate size is supplied.
- An empty SeaDex torrent list is not interpreted as UNMUXED. UNMUXED requires an explicit, separately verified theoretical-best signal; it must never be fabricated from missing torrents.

- SearchOrchestrator accepts per-provider options through a provider-name mapping. Provider-specific credentials and filters must not be broadcast to unrelated adapters; unknown provider names and non-mapping values are rejected before requests.

### Latest verification record

- Gate 6 code head `64de56469654f124d1d98ffecc2ed3ba2b91426b`: **127 passed in 0.24s** on Python 3.14.10.
- Push CI: https://github.com/askarne/anime-picker/actions/runs/52219471019
- Pull Request CI: https://github.com/askarne/anime-picker/actions/runs/52219475004
- Later commits are documentation-only and have their own CI runs.
- Live endpoint smoke tests remain unverified; provider detail contracts are based on the published NekoBT and TsukiHime API documentation. Do not interpret offline fixtures as proof of live availability.

## 8. Implementation sequence

1. Extend the domain model only where required for provenance, batch season coverage, and ranking explanations.
2. Implement deterministic release validation and deduplication.
3. Implement the three recommendation groups with strict eligibility filters.
4. Add focused unit tests and adversarial fixtures.
5. Add integration tests across provider normalization, identity binding, episode mapping, deduplication, and ranking.
6. Run the complete suite under Python 3.14.10; retain the previous Gate 1–5 suite as a regression baseline.
7. Update implementation status and documentation only after test evidence exists.

## 9. Non-goals

Gate 6 does not implement the UI, persistence, API routes, or production deployment. Those belong to Gate 7/8 unless a narrowly scoped interface change is required to expose the Gate 6 report.


## 10. Gate 6 acceptance matrix (reviewed 2026-12-28)

The matrix distinguishes automated offline evidence from live-provider evidence. A passing unit/integration test does not establish that a remote service is currently reachable or still matches its published contract.

| Acceptance requirement | Evidence in branch | Status |
|---|---|---|
| Exact target anime identity; unknown/mismatched identity excluded | `test_ranking.py` identity filtering; `test_release_discovery.py` identity mismatch and end-to-end pipeline | PASS |
| Season and episode number isolation | `test_ranking.py` season-scoped episode pools | PASS |
| Anime identity isolation | `test_ranking.py` identity filtering; release-discovery identity-binding tests | PASS |
| Episode-type isolation and UNKNOWN exclusion | `test_ranking.py::test_episode_types_remain_isolated_for_the_same_season_and_number`; `test_all_known_episode_types_have_independent_episode_pools`; `test_unknown_episode_type_does_not_create_episode_winner` | PASS — TV, SPECIAL, OVA, ONA, and MOVIE are asserted in independent pools; UNKNOWN is excluded from episode winners |
| WEB-only recommendation; no Blu-ray/OTHER fallback | `test_ranking.py` WEB eligibility and per-episode winner tests | PASS |
| Blu-ray batch requires known single season, valid manifest, file sizes and resolver confirmation | `test_ranking.py` batch rejection tests; `test_release_discovery.py::test_provider_file_manifest_flows_through_episode_binding_into_batch_ranking` | PASS |
| Multi-season/unresolved batch excluded from single-season winner | `test_ranking.py` batch diagnostics and rejection cases | PASS |
| SeaDex BEST/ALT/UNMUXED/NONE remain distinct; conflicts not applied | `test_ranking.py` SeaDex ordering/state tests; `test_release_discovery.py::test_seadex_conflicting_states_are_not_applied` | PASS |
| Same BTIH deduplicated with provenance; conflicting hashes kept separate | `test_release_discovery.py` pipeline; `test_ranking.py` provenance and dedup tests | PASS |
| Similar titles with different hashes not merged by title alone | `test_release_discovery.py` and deduplication tests | PASS |
| Invalid/zero sizes and malformed numeric metadata rejected safely | `test_release_normalization.py` malformed numeric cases; `test_ranking.py` invalid size cases | PASS |
| Batch manifest file-size sum must equal release aggregate size | `test_batch_manifest_rejects_size_sum_mismatch` | PASS |
| Supplied file offsets must be complete, start at zero, and be contiguous in manifest order | `test_batch_manifest_requires_contiguous_offsets_when_offsets_are_supplied`; `test_batch_manifest_rejects_partially_missing_offsets`; `test_batch_manifest_rejects_nonzero_first_offset` | PASS |
| OP/ED extras do not require episode mapping but remain in manifest integrity checks | `test_op_ed_assets_are_not_required_to_have_episode_mapping` | PASS |
| Raw provider payload, magnets, private magnets, and unreviewed upstream fields are excluded from public report serialization | `test_public_report_never_exposes_raw_provider_payload_or_private_magnets` | PASS |
| Provider partial/error states visible | `test_release_discovery.py::test_discovery_report_keeps_provider_failures_visible` | PASS |
| Deterministic best-overall explanation and trade-off policy | `test_ranking.py::test_best_overall_uses_documented_lexicographic_priority`; `test_best_overall_uses_seeders_before_size_within_same_quality_and_kind` | PASS |
| Duplicate provider names / provider-specific option isolation | `test_orchestrator.py` duplicate names and provider option validation tests | PASS |
| Gate 1–5 regression retained | User-reported pre-Gate-6 baseline 77/77; current complete suite includes all branch tests | PASS in current suite; baseline retained as historical reference |
| Live NekoBT/TsukiHime/SeaDex contract and availability smoke tests | Push #313 and PR #314: 6/6 read-only operations passed on the same code commit; NekoBT search/detail, TsukiHime search/S01 detail/S02 detail, SeaDex lookup | PASS — representative live smoke only; not exhaustive schema or episode-mapping proof |

### Ranking policy verified by adversarial tests

Best Overall is lexicographic, not a weighted score: SeaDex curation state, release kind, seeder count, then size (with deterministic tie-breaking). The tests now explicitly prove that a BEST WEB release outranks a BEST OTHER release regardless of seeder/size advantages, and that seeders outrank size when curation state and release kind are equal. The smallest-WEB-per-episode and Blu-ray-batch recommendations remain separate policies with their own eligibility filters.

### Gate 6 acceptance closure review

1. **PASS:** official AniDB XML crosswalk and 38 explicit S01/S02 EpisodeBinding records are committed in `tests/fixtures/anidb/frieren_official_crosswalk_bindings.json`; synthetic fixture IDs remain test-only.
2. **PASS:** live NekoBT/TsukiHime manifests resolved through Gate 5 EpisodeResolver: NekoBT S02 10/10 plus OP3/ED3 extras; TsukiHime S01 28/28; TsukiHime S02 10/10. No media_episode_ids positional inference is used.
3. **PASS for observed contract scope:** optional-field/type validation covers the observed NekoBT, TsukiHime, and SeaDex production responses; malformed mixed rows and malformed SeaDex optional fields have regression tests. This does not claim every future upstream record is identical.
4. **PASS:** SeaDex entry-level theoreticalBest/incomplete/notes remain separate from torrent-level BEST/ALT; tests validate field preservation and type rejection. Live smoke validates types when those fields are present but does not claim the current Frieren record contains each field.
5. **PASS:** full Python 3.14.10 suite passed on both Push #360 (173 in 0.40s) and PR #363 (173 in 0.61s), alongside all live jobs.

**Gate 6 acceptance is complete for the defined matrix.** Broader provider coverage, UI/API integration, persistence, and release hardening are outside this gate and remain Gate 7/8 work.



### Additional type-isolation verification

- Commit `f08eeeb58280390df7f7f948c7e3b185a167d2bf` adds a direct all-known-types isolation test covering TV, SPECIAL, OVA, ONA, and MOVIE under the same season and episode number.
- Push CI run #154 passed on Python 3.14.10: **131 passed in 0.41s**. Run: https://github.com/askarne/anime-picker/actions/runs/52220985493
- The matrix now marks all known episode-type isolation as covered. This is a deterministic unit-test guarantee, not evidence about provider-side classification accuracy.


### Provider fixture provenance audit (2026-12-28)

- The committed SeaDex JSON files are explicitly synthetic; the entries fixture contains placeholder identifiers and hashes, while the release-group and torrent fixtures intentionally omit relationship fields.
- NekoBT and TsukiHime adapter payloads are inline `httpx.MockTransport` examples, not captured provider responses.
- Existing tests exercise the documented response envelopes and important negative cases, including rate limits, invalid schemas, redacted SeaDex hashes, conflicting curation states, and incomplete/unresolved batch eligibility.
- **Fixture source review: COMPLETE. Real-payload validation: NOT VERIFIED.** No live response is represented as a fixture, and synthetic tests do not prove current production API behavior.


### Latest manifest integrity and public-report security verification (2026-12-28)

- PR head: `83b38052f43c7baec639cac02c85ec0e9c3cc52d`.
- Python: 3.14.10.
- Full regression suite: **139 passed in 0.33s**.
- PR CI: https://github.com/askarne/anime-picker/actions/runs/52231851595
- Push CI: https://github.com/askarne/anime-picker/actions/runs/52231848347
- The new manifest checks use synthetic test data. They do not claim that the complete user-supplied NekoBT or TsukiHime payload has been committed as a raw fixture.
- Live provider availability remains **NOT VERIFIED**.


### SeaDex lookup identity binding (2026-12-28)

- A successful SeaDex lookup is eligible for enrichment only when its positive integer `anilist_id` exactly matches the AniList ID encoded in the confirmed canonical `anime_identity` key (`anilist:<id>`).
- A mismatch, malformed identity key, or invalid lookup ID returns a diagnostic and applies neither curation state nor file manifest.
- Exact valid BTIH matching remains mandatory after the identity check.
- Regression coverage: a SeaDex lookup for AniList ID 2 must not enrich a release whose confirmed identity is `anilist:1`, even when the BTIH strings match.
- This guard prevents cross-anime enrichment caused by passing a valid but incorrectly scoped lookup object.


### SeaDex lookup identity binding (2026-12-28)

- A successful SeaDex lookup is eligible for enrichment only when its positive integer `anilist_id` exactly matches the AniList ID encoded in the confirmed canonical `anime_identity` key (`anilist:<id>`).
- A mismatch, malformed identity key, or invalid lookup ID returns a diagnostic and applies neither curation state nor file manifest.
- Exact valid BTIH matching remains mandatory after the identity check.
- Regression coverage: a SeaDex lookup for AniList ID 2 must not enrich a release whose confirmed identity is `anilist:1`, even when the BTIH strings match.
- This guard prevents cross-anime enrichment caused by passing a valid but incorrectly scoped lookup object.


### Manifest declared-count integrity (2026-12-28)

- Provider `filecount` / `file_count` is preserved as `manifest_declared_file_count` when a detail manifest is normalized.
- The field is transferred from enriched NekoBT and TsukiHime detail payloads to the release's safe public diagnostics allowlist.
- A batch is rejected with `incomplete_manifest_file_count` when the declared count differs from the number of returned file entries, even if the returned file sizes happen to sum to the release aggregate size.
- Invalid declared counts are retained for validation and rejected as `invalid_manifest_declared_file_count`; they are not silently treated as absent.
- Regression coverage includes an intentionally partial TsukiHime detail manifest and invalid boolean count input.
- This count check supplements aggregate-size and offset-contiguity checks; it does not establish episode mapping confidence.


### Declared manifest-count regression result (2026-12-28)

- Code under test includes commits `191b213`, `b979313`, `93481f0`, `951d733`, `51e91f3`, `4559554`, and `7595136`.
- Python version: **3.14.10**.
- Full regression suite: **142 passed in 0.49s**.
- CI run #208: https://github.com/askarne/anime-picker/actions/runs/52232869639
- The tested cases explicitly reject a declared file count mismatch even when file sizes sum to the release total, and reject invalid declared count values.
- The suite uses synthetic/mock HTTP payloads; it does not establish live API availability or claim the full user-provided partial TsukiHime response was captured as a fixture.


### TsukiHime partial-manifest end-to-end regression (2026-12-28)

- Added `test_tsukihime_partial_detail_manifest_is_rejected_by_full_ranking_pipeline` in `tests/providers/test_adapters.py`.
- The mocked TsukiHime search/detail flow declares two files but returns one; that single file's byte length deliberately equals the release aggregate size.
- The adapter preserves the declared count, and Gate 6 Ranking rejects the Blu-ray batch with `incomplete_manifest_file_count`; it does not select the batch as the winner.
- Provider status remains `OK` because search/detail transport and schema handling succeeded; manifest eligibility is a separate ranking decision.
- Python 3.14.10 full regression suite: **143 passed in 0.29s**.
- CI run #216: https://github.com/askarne/anime-picker/actions/runs/52233106805


### SeaDex duplicate-BTIH manifest conflict handling (2026-12-28)

- When multiple SeaDex torrent records share an exact canonical BTIH, conflicting curation states remain unapplied (existing behavior).
- When the curation state agrees but non-empty normalized file manifests or positive aggregate sizes disagree, the curation state may be retained, but no arbitrary file manifest is attached; a warning identifies the BTIH conflict.
- When duplicate exact-BTIH rows agree and only one row carries a file manifest, that available manifest is used. Provider file metadata remains at confidence 0.0.
- Regression tests: `test_seadex_same_btih_conflicting_manifests_are_diagnosed_and_not_applied` and `test_seadex_uses_available_manifest_when_duplicate_exact_hash_row_is_empty`.
- Python 3.14.10 full regression suite: **145 passed in 0.50s**.
- CI run #223: https://github.com/askarne/anime-picker/actions/runs/52233255390


### Live provider contract observations and TsukiHime root detail support (2026-12-28)

- Live verification is performed by a read-only GitHub Actions workflow. Sanitized artifacts retain field names and counts only; raw payloads, magnet links, private hashes, and download URLs are not persisted.
- Latest fully successful run at the time of this entry: #243, commit `a223b9c7de3e2faa7bdecec9529d0e9f43cea8da`, Python 3.14.10, **146 passed in 0.53s**, and **5/5 live operations passed**.
- NekoBT search returned 2 rows (HTTP 200); its detail endpoint returned 12 file entries with observed `path`, `name`, `length`, and `offset` fields.
- TsukiHime search returned 2 rows (HTTP 200); its detail endpoint returned 28 file entries with observed `filename`, `size`, `state`, language, checksum, link, and attachment fields.
- TsukiHime detail was observed with a torrent object directly at the JSON root, not nested under `data`. The adapter now accepts both the root-object form and the `data` object form; a dedicated test covers the root-object variant.
- SeaDex lookup returned one matching entry and two expanded torrent records, each with ten file entries. Observed torrent fields include `infoHash`, `isBest`, `dualAudio`, `releaseGroup`, `tracker`, `url`, and `files`; observed file fields include `name` and `length`.
- These are live shape/field-presence observations, not a complete formal schema guarantee. Optional value types, every production record variant, all detail IDs, and file-to-episode identity mapping still require explicit validation.
- The smoke workflow retries one transient 500/502/503/504 response once, in addition to its bounded 429 retry. A prior NekoBT HTTP 500 was followed by a successful subsequent five-operation run.


### Live manifest integrity assertions (2026-12-28)

- The read-only smoke workflow validates field values and aggregate invariants on the representative live search/detail records, in addition to HTTP status and JSON structure.
- NekoBT detail sample: 12 files; each has a path/name, positive integer `length`, and non-negative integer `offset`. Offsets are contiguous in returned order, and the sum of lengths equals the declared release size: **6,107,202,578 bytes**.
- TsukiHime detail sample: 28 files; each has a filename and positive integer `size`. The detail file count matches declared `filecount`, and the sum of file sizes equals declared `totalsize`: **8,423,228,390 bytes**.
- SeaDex sample: one matching AniList entry, two expanded torrent records, ten files per torrent. `isBest` and `dualAudio` are boolean when present; each file has a non-empty name and positive integer length.
- CI run #249 passed on Python 3.14.10 with **146 tests passed in 0.45s** and all **5/5** live operations passing: https://github.com/askarne/anime-picker/actions/runs/52236474634
- These are sample-level manifest integrity checks. They do not establish Episode Resolver-confirmed season/episode/type mappings, validate every optional field value across all provider records, or guarantee future endpoint stability.


## Gate 5 batch-manifest episode binding

Batch file episode identities are attached only through
`release_discovery.resolve_batch_manifest`. The bridge requires the already
confirmed `AnimeIdentity`, an explicit AniDB identity mapping, the AniDB anime
record, and any independently verified `EpisodeBinding` values needed to
establish season/absolute numbering. Each filename must contain exactly one
explicit `SxxEyy` token, and its season must equal the release season before
the resolver is called.

Only a Gate 5 `RESOLVED` result is bound to a file. Ambiguous, unmatched,
unverified, malformed, or season-conflicting files remain unresolved and
therefore cannot make a Blu-ray batch eligible. OP/ED assets remain in manifest
size/offset validation but are not submitted to the episode resolver.
Provider arrays such as NekoBT `media_episode_ids` are retained as provenance;
they are never zipped to filenames by array position. SeaDex BTIH matching
continues to establish curation provenance only, not per-file episode identity.


## 11. Current bridge and live-provider verification (2026-12-28)

- Gate 5 → Gate 6 bridge: `resolve_batch_manifest` in `src/anime_picker/release_discovery.py`.
- The bridge requires an exact confirmed identity match, a batch release, and explicit `EpisodeBinding` values. It parses one unambiguous `SxxEyy` token from each episode filename, checks the filename season against the release season, then delegates to `EpisodeResolver`.
- Only a `RESOLVED` EpisodeResolver result is bound to a file. OP/ED assets are reported as `NON_EPISODE_EXTRA`; malformed/ambiguous filenames and unmatched episodes remain unresolved.
- It intentionally does not associate NekoBT `media_episode_ids` with filenames by array position.
- Bridge regression tests and the full suite passed: **152 passed** on Python 3.14.10.
- Live smoke passed **6/6** operations: NekoBT search/detail, TsukiHime search/S01 detail/S02 detail (ID 26062), and SeaDex lookup.
- TsukiHime S02 live detail verified 10 explicit S02E01..S02E10 filenames and a file-size sum of 3,206,426,111 bytes.
- CI runs: push https://github.com/askarne/anime-picker/actions/runs/52238257494; PR https://github.com/askarne/anime-picker/actions/runs/52238263494.
- Evidence boundary: live provider smoke validates HTTP/schema/manifest integrity, not a complete live provider → AniDB → EpisodeResolver mapping.
- Frieren S01 and S02 crosswalks are now verified by official AniDB HTTP XML: S01 AID 17617 / MAL 52991 / AniList 154587 (28 regular episodes); S02 AID 18886 / MAL 59978 / AniList 182255 (10 regular episodes). Actual episode IDs are preserved in `tests/fixtures/anidb/frieren_official_crosswalk_bindings.json`; the remaining task is to pass representative live provider manifests through the resolver with these bindings.
- Gate 6 is still in progress; UI/API integration and release hardening remain outside this gate.


## 12. Frieren S02 synthetic resolver contract test (2026-12-28)

- A synthetic AniDB XML contract fixture covers AniDB record ID 18886 and an exact MAL resource identifier 59978, paired with AniList candidate ID 182255.
- The fixture is explicitly synthetic: episode IDs 880001..880010 are test-only and are not claimed to be real AniDB episode IDs.
- The regression test passes through `map_from_anidb_xml`, Gate 5 `EpisodeResolver`, and Gate 6 `resolve_batch_manifest`.
- Ten explicit S02E01..S02E10 files resolve only when season-2 EpisodeBinding values are supplied; OP3/ED3 remain unbound extras; a mismatched MAL ID is rejected.
- Verification: **153 passed in 0.57s** on Python 3.14.10, plus live provider smoke **6/6**. Push #296: https://github.com/askarne/anime-picker/actions/runs/52239858775; PR #297: https://github.com/askarne/anime-picker/actions/runs/52239864841.
- The test validates adapter/resolver contract behavior, not live AniDB resource data. Official AniDB HTTP XML verification remains pending because the provider requires a registered client name/version.


### SeaDex entry-level Unmuxed metadata preservation (2026-12-28)

- The official SeaDex entry page renders `entry.theoreticalBest` as a separate card labelled **Unmuxed** and **Best**; it is not one of the torrent records. Torrent records are independently grouped by `isBest` into Best and Alt.
- The same page renders `entry.incomplete` as an entry-level warning. These fields must not be collapsed into torrent-level `SeaDexState` or used to fabricate a downloadable Release.
- `SeaDexEntry` now preserves optional `theoreticalBest`, `incomplete`, and `notes` values as typed fields, while retaining the original entry object as provenance.
- Invalid types for those optional fields make the lookup `INVALID_SCHEMA`; an absent field receives its neutral default.
- Regression coverage: `test_seadex_preserves_entry_level_theoretical_best_and_incomplete_metadata` and `test_seadex_rejects_invalid_entry_level_metadata_types`.
- The tests use synthetic payloads. This change preserves the official UI's entry-level semantics but does not claim that the current live Frieren entry contains a theoretical-best or incomplete value.
- Official source references: https://github.com/seadex-moe/seadex/blob/main/sk/src/routes/%5Bid%5D/%2Bpage.svelte and https://github.com/seadex-moe/seadex/tree/main/pb/pb_migrations.


### Latest SeaDex entry metadata and Gate 6 verification — 2026-12-28

- `SeaDexEntry` now preserves entry-level `theoreticalBest`, `incomplete`, and `notes`; these are not converted into torrent records. The official SeaDex page renders `theoreticalBest` separately as an Unmuxed/Best card and groups torrent records by `isBest`.
- Invalid types for these optional entry fields return `INVALID_SCHEMA`; absent fields receive neutral defaults.
- Synthetic regression tests cover valid metadata preservation and invalid field types.
- Push run #313 and PR run #314 both passed on code commit `8ee98b8da0862051abb8a7764e167f3f1bcc79ac`, Python 3.14.10: **157 passed** (0.56s push; 0.53s PR); live smoke **6/6** in both runs.
- Push: https://github.com/askarne/anime-picker/actions/runs/52241156346
- PR: https://github.com/askarne/anime-picker/actions/runs/52241161880
- The live smoke validates public provider reachability and sample manifest invariants. It does not validate the Frieren AniDB crosswalk or live file-to-episode resolver binding.


### Official AniDB crosswalk verification gate — 2026-12-28

- Workflow job `live-anidb-crosswalk` performs read-only official XML checks for S01 (AID 17617, MAL 52991, AniList 154587, 28 regular episodes) and S02 (AID 18886, MAL 59978, AniList 182255, 10 regular episodes).
- Promotion to VERIFIED requires exact resource type 2 MAL match, requested AID match, TV Series type, complete regular episode sequence, and unique episode IDs. Successful execution uploads `gate6-anidb-crosswalk-evidence.json` with actual episode binding tuples; no raw AniDB XML is uploaded.
- Configure repository secrets `ANIDB_HTTP_CLIENT_NAME` and `ANIDB_HTTP_CLIENT_VERSION` with a registered AniDB HTTP API client to run the probe. Do not put these credentials in source or chat.
- Push Run #321 and PR Run #322 both passed their regression and provider-smoke jobs (157 tests, live smoke 6/6), but the AniDB job was SKIPPED because those secrets are absent. Therefore the crosswalk is still NOT VERIFIED and Gate 6 is not closed.


## 13. Official AniDB crosswalk verification and real episode IDs (2026-12-28)

- The first authenticated workflow response had HTTP 200 and an XML media type, but the body was gzip-compressed. The verification job was corrected to decompress gzip before parsing.
- Official AniDB HTTP XML confirmed:
  - S01: AniDB 17617, MAL 52991, AniList 154587, 28 regular episodes.
  - S02: AniDB 18886, MAL 59978, AniList 182255, 10 regular episodes.
- The verification checks exact AID, `TV Series`, exact MAL resource type 2 identifier, complete regular episode numbering, and unique AniDB episode IDs.
- The 38 actual AniDB episode IDs and explicit season/episode assignments are preserved in `tests/fixtures/anidb/frieren_official_crosswalk_bindings.json`. Do not substitute the synthetic IDs in `frieren_s02_contract.xml` for these official IDs.
- Push Run #334 and PR Run #336 both passed: 157 regression tests on Python 3.14.10, live provider smoke 6/6, and official AniDB crosswalk verification.
- Evidence artifacts: Push AniDB artifact `18030082822`; PR AniDB artifact `18031610200`.
- Remaining Gate 6 acceptance work: feed these verified bindings into representative live NekoBT/TsukiHime manifests through Gate 5 `EpisodeResolver`, preserving OP/ED as extras and refusing positional mapping of NekoBT `media_episode_ids`; then finish optional-field schema review.


## 14. Live manifest → official AniDB → Gate 5 resolver integration (2026-12-28)

- A new CI job consumes the sanitized live provider manifest artifact and the official AniDB crosswalk artifact from the same run.
- It constructs explicit season bindings from the 38 verified official AniDB episode IDs and calls `resolve_batch_manifest`, which delegates each explicit SxxEyy filename to Gate 5 `EpisodeResolver`.
- Results:
  - NekoBT S02: 10/10 episode files resolved; OP3 and ED3 remain 2 non-episode extras.
  - TsukiHime S01: 28/28 resolved.
  - TsukiHime S02: 10/10 resolved.
  - Total: 48/48 episode files resolved over three live manifests.
- Push #343 and PR #344 passed all four jobs, including regression (157 tests), provider smoke (6/6), official AniDB crosswalk, and live manifest resolver (3/3).
- Evidence artifacts: Push live resolver artifact `18031515815`; PR artifact `18030288018`.
- The integration explicitly rejects unresolved/ambiguous filenames, wrong seasons, missing mappings, and unexpected extras. It does not use NekoBT `media_episode_ids` array position.
- Remaining Gate 6 acceptance work: broader optional-field/type schema review. Gate 7/8 remain out of scope.


## 15. Gate 6 acceptance complete — 2026-12-28

- Push Run #360: https://github.com/askarne/anime-picker/actions/runs/52249147560
- PR Run #363: https://github.com/askarne/anime-picker/actions/runs/52249186935
- Both runs passed all four jobs: regression suite, live provider smoke, official AniDB crosswalk, and live manifest EpisodeResolver integration.
- Regression: Python 3.14.10; Push **173 passed in 0.40s**; PR **173 passed in 0.61s**.
- Live provider smoke: **6/6** operations on both runs, including optional-field type checks across all returned SeaDex entries/torrents/files and the observed NekoBT/TsukiHime search/detail records.
- Official AniDB crosswalk: S01 and S02 verified with 38 actual episode IDs.
- Live resolver: NekoBT S02 10/10, TsukiHime S01 28/28, TsukiHime S02 10/10; OP3/ED3 remain extras.
- Optional-field schema review and regression coverage completed for the observed production records. This is representative evidence, not a universal promise about future provider payloads.
- Gate 6 is accepted as complete against its defined matrix. PR #1 remains Draft/open/unmerged; Gate 7 and Gate 8 have not started and require user approval.
