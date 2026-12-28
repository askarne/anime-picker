# Gate 6 — Release Discovery & Ranking

**Status:** Implementation in progress on the dedicated Gate 6 branch; latest integration changes await a fresh CI run.
**Branch:** `gate6/release-discovery-ranking`
**Base:** `main` at `28a9387ffe0a337ad216e11e83801131760af8ce`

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
- SeaDex `BEST` may receive preference for quality; `ALT` is a distinct alternative; `UNMUXED` must be explicitly labelled as requiring processing and must not be represented as a ready-to-play release.
- Do not treat file size as a proxy for quality. Size may be a tie-breaker only after eligibility and quality dimensions.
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
- whether any source failed or returned a partial result.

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

## 7. Current code observations to resolve during implementation

- `ranking.py` currently admits `anime_identity is None` into the general valid pool; this violates the strict identity contract.
- The current smallest-WEB grouping already avoids WEB-to-Blu-ray fallback and uses season/type/episode keys, but must be verified against absolute numbering and batch file coverage.
- The current Blu-ray batch selector requires identity and known season, but does not yet validate that batch files belong to one season.
- `best_overall` currently sorts all valid candidates without an explicit identity-only filter and emits no per-item explanation.
- The current report does not expose deduplication provenance or provider-level diagnostics.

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
