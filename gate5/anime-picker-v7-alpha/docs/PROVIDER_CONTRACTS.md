# Provider Adapter Contracts — Gate 1

## Shared rules

- Every adapter returns a provider-specific result and never leaks credentials into result errors.
- Search query is capped at 200 characters; result limit is clamped to 1..100 where applicable.
- Redirects are disabled by default. Redirect support, if ever required, must validate each destination.
- HTTP 429 maps to `RATE_LIMITED`; numeric `Retry-After` is preserved.
- Unexpected JSON shape maps to `INVALID_SCHEMA`, not `EMPTY`.
- Unknown/missing size remains zero and must be treated as unknown in presentation, not as a genuinely zero-byte release.
- Raw source fields are retained for traceability; UI must whitelist fields and never render raw provider payload as HTML.

## TsukiHime

- Base: `https://api.tsukihime.org/v1`
- Search: `GET /search/torrents`
- Parameters implemented: `q`, `limit`, `offset`, optional `anime_id`, `group_id`, `audiolang`, `sublang`.
- Accepted list containers: top-level list or `results`/`items`/`torrents` arrays (including nested `data`).
- Adapter does not assume that a result's anime identity is canonical; metadata mapping remains unresolved.

## nekoBT

- Base: `https://nekobt.to/api/v1`
- Search: `GET /torrents/search`
- Parameters implemented: `query`, `limit`, `sort_by`, optional `batch`, `media_id`, `hardsub`, `otl`, `mtl`.
- Search is attempted without credentials. An optional `ssid` is sent only as a Cookie header; callers must load it from server-side secret storage, never browser query parameters or logs.
- `media_episode_ids` and `media_id` are retained in provenance for later episode graph linking.

## SeaDex

- Lookup: `GET https://seadex.moe/api/collections/entries/records`
- Required query: `filter=alID=<verified AniList ID>`, `expand=trs`, `perPage` bounded to 1..100, and `skipTotal=true`.
- The `trs` expanded relation is parsed as torrent records. The adapter keeps SeaDex records separate from Anime Picker's normalized `Release` objects.
- Torrent fields currently consumed from the documented public record shape: `id`, `releaseGroup`, `tracker`, `url`, `infoHash`, `isBest`, `dualAudio`, `files`, and `size`.
- `isBest=true` maps to `BEST`; `isBest=false` on a related SeaDex torrent maps to `ALT`. Missing or malformed values map to `NONE`; no title/size heuristic is used.
- `infoHash="<redacted>"` is private/unavailable and must never be converted into a magnet link.
- An empty `trs` list does **not** prove `UNMUXED`. `UNMUXED` remains unresolved until a documented explicit source field/contract is verified.
- `releaseGroup` is preserved as the torrent's source value; the adapter does not independently query `releaseGroups` or guess join keys.
- SeaDex is a curation/metadata source, not a file host or a guarantee that a torrent is downloadable.

## Verification boundary

SeaDex fixtures in `tests/fixtures/seadex/` are synthetic contract fixtures, not captured live responses. Tests validate parsing and HTTP behavior against the documented response pattern; they do not constitute a live uptime check or guarantee that upstream schemas have not changed. Before enabling live production use, verify the current host, relation name, public API rules, and representative payloads against the live service.

## AniDB — Gate 4

- Read-only endpoint: `http://api.anidb.net:9001/httpapi`, request `anime`, `protover=1`.
- AniDB requires a registered HTTP API client name and version. Configure these server-side as `client_name` and `client_version`; no API key or AniDB user credentials are used by this read-only adapter.
- HTTP API pacing is at least one request every two seconds. The adapter enforces this across concurrent requests per provider instance, uses a bounded in-memory 24-hour cache by default, and coalesces concurrent identical lookups (single-flight).
- XML payload size is capped at 2 MB; malformed XML, DTD/entity declarations, duplicate episode IDs, invalid IDs, and response/request ID mismatches are rejected.
- AniDB anime-level type is retained separately: TV Series → TV, Movie → MOVIE, OVA → OVA, Web/ONA → ONA, Special → SPECIAL, and unrecognized types → OTHER. The original source type is preserved.
- Episode type codes 1 and 2 map to regular TV and SPECIAL respectively. Other codes are retained numerically and classified UNKNOWN; they are not silently mixed into regular episode numbering.
- AniDB episode IDs, raw episode numbers, air dates, titles, and update dates are retained. The adapter does not invent season numbers or absolute numbering; `absolute_number` remains `None` because the AniDB HTTP XML episode record used here does not provide a verified absolute-number field.
- AniList↔AniDB mapping is accepted only when the AniList candidate has exactly one MAL external ID and the AniDB XML contains an exact matching identifier under resource type 2 (the MyAnimeList mapping convention used by established AniDB HTTP API client implementations). Title similarity is not mapping evidence. This mapping convention must be rechecked against a current live payload before production reliance.
- AniDB related anime IDs and relation labels are preserved; they do not merge separate works or seasons into one identity.
- Tests use synthetic XML and `httpx.MockTransport`; no live AniDB calls were made. The official AniDB wiki was not accessible during this implementation; the HTTP API contract was cross-checked against established client implementations and API references. Treat live compatibility as pending.


## Optional-field and row-shape validation — Gate 6 review (2026-12-28)

- Search result arrays must contain objects only. Mixed arrays are INVALID_SCHEMA; malformed rows are not silently filtered out.
- Provider batch flags are accepted as booleans only. A string such as "false" is not truthy batch metadata.
- NekoBT media_episode_ids is retained as provenance and validated as an array of positive integer IDs when present. It is never zipped to filenames by array position.
- NekoBT optional media_id, filesize, seeders, leechers, completed, video_codec, video_type, btih, audio, and subtitles are type-checked by the live smoke contract when present.
- TsukiHime optional totalsize, filecount, seeders, leechers, btih/infohash, and group are type-checked when present. File names may use filename, name, or path; sizes must be positive integer byte values or digit strings.
- SeaDex entry IDs and AniList IDs are validated without accepting booleans/floats. The expanded trs relation must be present. Optional entry fields theoreticalBest and notes are strings; incomplete is boolean. Torrent optional fields releaseGroup, tracker, url, and infoHash are strings; isBest and dualAudio are booleans; size is a non-negative integer. If a file list is present, every row must have a non-empty name/filename/path and a positive byte length.
- Malformed optional values return INVALID_SCHEMA; they are not coerced to defaults or silently dropped. Missing optional fields retain their documented neutral defaults.
- The live smoke checks all rows in the observed search arrays, all SeaDex entries/torrents/files in the observed response, and the full detail manifests used by the resolver integration. Its coverage remains a representative live sample, not an exhaustive guarantee over every provider record.
