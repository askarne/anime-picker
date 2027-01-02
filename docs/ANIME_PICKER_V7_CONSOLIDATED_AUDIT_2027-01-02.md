# Anime Picker V7 — Consolidated Engineering Audit

**Audit date:** 2027-01-02  
**Reviewed ref:** `maintenance/repository-consolidation-2027`  
**Reviewed application:** `gate5/anime-picker-v7-alpha/`  
**Purpose:** Reconcile the 2026-12-27 V5/V6 audit with the actual V7 code now present in the repository. This is a source review, not a claim that production/live-provider acceptance has passed.

## 1. Executive decision

**Keep V7 as the only active implementation. Do not merge V5.8.15 or V6.2.0 into it.**

The previous audit's architectural recommendations have largely been implemented in V7 already. Re-applying the old V6 findings as if they were still present would cause duplicate work and could regress the newer identity, episode, provider, and ranking safeguards.

The V5 and V6 ZIPs remain immutable reference archives. Extracted source files must not be copied over the active V7 tree.

## 2. Reconciliation of the previous audit

| Previous finding | V7 source evidence | Current assessment |
|---|---|---|
| nekoBT incorrectly required a key for public search | `providers/nekobt.py` sends an optional `ssid` cookie; search has no mandatory-key gate | **Resolved in reviewed code** |
| nekoBT used the wrong sort parameter | Search sends `sort_by` | **Resolved in reviewed code** |
| nekoBT media resolve used the wrong identifier shape | `resolve_media_id` sends `id=anilist-{id}` and validates the returned AniList ID | **Resolved in reviewed code** |
| nekoBT episode IDs were discarded | Normalization preserves `media_episode_ids` as `raw_episode_ids`; enrichment retains raw source metadata | **Preserved, but downstream episode binding must remain evidence-gated** |
| Seasons and anime identities collided in ranking | `ranking.py` keys episode buckets by season/type/episode and filters by anime identity; tests cover cross-season and cross-anime collisions | **Resolved with regression coverage** |
| Smallest-WEB could fall back to Blu-ray | `test_smallest_web_never_falls_back_to_bluray` asserts an empty WEB result when only Blu-ray exists | **Resolved with regression coverage** |
| Multi-season batch files could be mixed | Ranking validates batch season consistency and manifest resolution; tests reject mixed-season and unresolved manifests | **Resolved with regression coverage** |
| SeaDex was reduced to a boolean | Dedicated `providers/seadex.py` parses entries/torrents separately; domain/ranking retain BEST/ALT/UNMUXED states and theoretical-best metadata | **Substantially resolved; retain state-specific tests** |
| V6 arbitrary RSS URL created SSRF risk | V7 API does not expose the old arbitrary `nyaa_rss_url` query flow; `security.py` provides HTTPS host allowlisting | **Old attack surface not found in reviewed API; verify all future feed callers use the validator** |
| V6 exposed nekoBT keys in query strings | V7 UI settings use POST JSON; provider credentials are passed server-side as an optional cookie | **Old query-string flow not found in reviewed V7 UI/API** |
| V6 HTML construction allowed XSS/inline-handler injection | Reviewed `app.js`, `names.js`, and `settings.js` build nodes with DOM APIs, use `textContent`, and bind with `addEventListener`; API sets a restrictive CSP | **Old pattern not found in reviewed frontend files** |
| V5 treated Nyaa page ID as BTIH | V7 ranking validates canonical BTIH and exposes a magnet only when the magnet hash agrees with the release hash | **Protected in current ranking path; retain malformed-hash tests** |
| V5 defaulted unknown seasons to S01 / episode count to 12 | V7 keeps provider season and effective selected season separately; episode resolver tests explicitly reject invented season/absolute numbers | **Resolved in current model and tests** |
| V5 had an unbounded cache | V7 API has bounded per-client rate-limit buckets and bounded search concurrency; no equivalent old global result cache was found in the reviewed API sections | **Old cache finding not applicable as written; inspect any newly added caches independently** |
| AnimeTosho original and NEW were conflated | V7 names `animetosho` (legacy) and `animetosho_new` separately; NEW adapter is identity-first when AniDB ID is available and marks title fallback unverified | **Separated; legacy source health must be monitored and must not be treated as authoritative** |

## 3. Current V7 architecture observed

The active tree contains distinct modules for:

- Domain entities and namespaced external IDs.
- Candidate identity selection and exact identity verification.
- Episode resolution with explicit bindings, ambiguity handling, episode types, and season context.
- Provider adapters for AniList, AniDB, nekoBT, TsukiHime, SeaDex, AnimeTosho (legacy and NEW), AniRena, TokyoTosho, TokyoInsider, AniMap, Aniworks, MAL, Jikan, Kitsu, and optional Tenrai metadata.
- Release normalization, deduplication, ranking, and file-manifest handling.
- API, static UI, provider settings, fixtures, provider diagnostics, and regression tests.

Provider presence in the source tree is not proof of current upstream availability. Each adapter must continue to report DISABLED, UNAVAILABLE, RATE_LIMITED, INVALID_SCHEMA, PARTIAL, or EMPTY distinctly rather than silently presenting failure as an empty successful search.

## 4. Confirmed safeguards in reviewed V7 code

### Identity and episode correctness
- Provider title similarity is not treated as identity proof.
- Release identity is checked against exact AniList IDs or a trusted provider-native crosswalk.
- Missing identity is not a wildcard in ranking.
- AniDB episode resolution requires a verified AniList/MAL/AniDB crosswalk and the explicitly selected season.
- Ambiguous episode mappings are not silently resolved.
- Specials remain a distinct episode type.
- Unknown provider season is retained; selected season context is represented separately.

### Provider recovery and bounded work
- nekoBT uses `sort_by`, optional authentication, pagination, bounded detail concurrency, and explicit warnings when pagination/manifest retrieval is incomplete.
- TsukiHime and other adapters handle rate limiting and provider errors.
- Search concurrency is bounded at the API layer.
- API requests have per-client rate limits and security response headers.
- The shared HTTP client disables automatic redirects.

### Release and SeaDex integrity
- Magnet exposure is guarded by BTIH consistency.
- Conflicting records sharing a hash are retained separately rather than blindly merged.
- SeaDex metadata is represented separately from a torrent download guarantee.
- WEB and Blu-ray ranking outputs are not conflated.
- Blu-ray batch ranking requires a known matching season and resolved file manifest.

### Frontend security
- The reviewed frontend files use DOM element creation and `textContent` for source-derived text.
- Event handlers are registered with `addEventListener`, not generated inline.
- API responses receive `no-store`; CSP, frame, content-type, referrer, and permissions headers are configured.

## 5. Remaining work — real acceptance gaps, not old V6 bugs

These items should be treated as acceptance work, not as permission to rewrite already-correct modules.

1. **Run the complete current Gate5 suite from the actual working tree after any code change.** The last user-reported run was `319 passed, 79 warnings`; this audit did not execute that local environment.
2. **Run the complete configured CI/Gate workflow on the exact candidate commit.** The reviewed maintenance branch currently has no Actions run associated with its head, and its commit status response contained no checks. Do not label this branch CI-green based on another branch's run.
3. **Run live provider smoke tests separately from unit tests.** Verify AniList, nekoBT, TsukiHime, SeaDex, AnimeTosho NEW, TokyoTosho, AniRena, and the optional providers where credentials/configuration exist. Record status, latency, pagination, and schema observations.
4. **Exercise the end-to-end browser journey.** Candidate search → explicit identity selection → season selection → provider search → episode table → batch manifests → source-page navigation → magnet copy / torrent-file link. Confirm source-page clicks do not trigger an unintended torrent download.
5. **Add or retain regression fixtures for nekoBT `media_episode_ids`.** The raw values are preserved; tests must demonstrate that they are only used for episode binding when their namespace and mapping contract are verified.
6. **Audit every feed/network URL call site.** `validate_feed_url` is only a useful control when all configurable feed callers actually invoke it. Keep redirects disabled and reject untrusted destinations.
7. **Verify AniDB registration configuration.** AniDB is intentionally unavailable when a registered client name/version is not configured; this must be clearly surfaced in settings/diagnostics and not mistaken for a broken release provider.
8. **Review optional and legacy providers.** AnimeTosho legacy must remain clearly distinct from AnimeTosho NEW. Do not promote a legacy/archive endpoint to a live source based on a successful parse of stale data.
9. **Resolve deprecation warnings deliberately.** The last local run reported Starlette TestClient/httpx and FastAPI `on_event` deprecations. These are maintenance tasks; they are not test failures, but should be addressed before a stable release.
10. **Production acceptance remains separate.** Validate deployment host allowlists, secrets, filesystem permissions for `.env`, reverse-proxy behavior, and real browser behavior before calling the release production-ready.

## 6. Repository and branch safety

- Keep `gate5/anime-picker-v7-alpha/` as the sole active application tree.
- Keep V5.8.15, V6.2.0, and the original documentation ZIP as immutable historical archives.
- Do not unpack old versions over V7.
- Do not merge historical branches merely to combine their names.
- Do not merge to `main` until the exact proposed commit has complete CI and acceptance evidence.
- Keep the existing Draft PR #3 as a separate review record unless its owner explicitly decides otherwise.

## 7. Verification record and limitations

- Source review performed against `maintenance/repository-consolidation-2027` on 2027-01-02.
- Inspected the V7 API/provider registration, nekoBT, SeaDex, AnimeTosho NEW/legacy implementation, ranking tests, episode resolver tests, provider recovery tests, security tests, and frontend JavaScript.
- Reviewed the uploaded V5.8.15, V6.2.0, and technical-documentation archive inventories, plus the 2026-12-27 engineering audit.
- The last locally reported V7 test result was **319 passed, 79 warnings**. This is historical user-provided evidence, not a test run performed by this audit.
- No application source code was changed as part of this audit. No claim is made that live upstream providers or production deployment were tested.

## Final decision

**V7 is the implementation to harden and release. V5/V6 are reference material only.** The old audit is now a migration history, not a current bug list. The next code change must be driven by a failing V7 acceptance test or a reproducible live-provider defect, with a regression test added in the same change.


## 8. Gate 6 acceptance update — 2027-01-02

This section supersedes the earlier "Remaining work" statements only for the checks explicitly listed below. It records a completed GitHub Actions run, not a local run on the maintainer's workstation or a production deployment.

**Workflow:** [Gate 6 regression — run #745](https://github.com/askarne/anime-picker/actions/runs/53230255804)  
**Event:** pull request #4  
**Exact tested head:** `06974d2468fd4c36a70d899afb8fac237d169939`  
**Final workflow conclusion:** SUCCESS (6/6 jobs).

| Gate 6 job | Result | Evidence |
|---|---|---|
| Full regression suite | PASS | `319 passed, 79 warnings` under Python 3.14.10 |
| Wheel/package UI assets | PASS | Built wheel contains `index.html`, `app.css`, and `app.js` |
| Browser integration smoke | PASS | FastAPI + Chromium; explicit identity selection, search, CSP, XSS-safe DOM; asserts the displayed file-name link targets the provider page, the separate torrent link targets the .torrent URL, and the copy-magnet control is rendered |
| Live provider smoke | PASS | 6/6 read-only operations: nekoBT search/detail, TsukiHime search/detail/S02 detail, SeaDex lookup; HTTP 200 |
| Official AniDB crosswalk | PASS | S01 and S02 official AniDB XML crosswalks and complete regular episode sequences |
| Live manifest episode resolution | PASS | 3/3 manifests resolved through Gate 5 EpisodeResolver: nekoBT S02 (10 episodes), TsukiHime S01 (28), TsukiHime S02 (10) |
| Live upstream browser journey | PASS | Chromium selected an AniList candidate and completed provider orchestration against real nekoBT/TsukiHime/SeaDex APIs; asserted provider statuses, no page errors, and no magnet string in the page body |

The workflow uploaded four retained, sanitized artifacts: regression JUnit, AniDB crosswalk evidence, live-provider evidence, and live-manifest resolution evidence. The browser journey result is recorded in the job log; it did not upload a separate artifact.

### What this closes

- The complete Gate 6 regression suite ran successfully on the exact PR head.
- The configured live-provider probes, official AniDB crosswalk, and manifest-to-episode resolver checks passed.
- The real-upstream browser search/orchestration smoke passed.

### What it does not close

- The live browser script currently stops after candidate selection and provider orchestration. The deterministic browser integration test does assert that the file-name link points to the provider page, the separate torrent link points to the .torrent URL, and the copy-magnet control is rendered. However, it does **not** click through to the external source page or execute/verify clipboard copying; the live browser test also does not cover episode-table and batch-manifest interactions. Those interaction-level checks still require a dedicated browser acceptance test.
- The live probes cover nekoBT, TsukiHime, SeaDex, and AniDB only. They do not establish availability of every optional/legacy provider, including AnimeTosho legacy/NEW, TokyoTosho, AniRena, and others.
- The workflow does not constitute production acceptance: deployed host allowlists, secrets and filesystem permissions, reverse proxy, and the user's actual desktop browser remain untested.
- The 79 Python warnings remain. GitHub Actions also emitted Node.js 20 action-runtime deprecation warnings and a Node `punycode` deprecation warning; these are maintenance items, not failed checks.
- The every-call-site feed URL validator audit and a dedicated regression test proving the safe downstream use of nekoBT `media_episode_ids` remain open.

**Updated decision:** Gate 6 is green for the exact PR #4 head. V7's regression and the stated live-provider/manifest/browser-search acceptance checks passed. Do not describe the entire release as production-ready, and do not claim the full source-page/download journey is covered until its dedicated browser test exists.
