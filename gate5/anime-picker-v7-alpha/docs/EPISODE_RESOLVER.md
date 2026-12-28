# Gate 5 — Episode Resolver

`anime_picker.episode_resolver` resolves an `EpisodeQuery` against one confirmed
`AnimeIdentity`, an `AniDBIdentityMapping` obtained from `map_from_anidb_xml`,
and the corresponding `AniDBAnime`. Obtain the mapping from the same XML used
to parse the anime. The resolver checks IDs but does not authenticate arbitrary
caller-created mapping objects.

## Contract

- `RESOLVED`: exactly one matching source episode; `resolved` exposes the candidate.
- `AMBIGUOUS`: multiple candidates; no automatic selection.
- `NO_MATCH`: no matching episode (including missing requested season/absolute evidence).
- `UNVERIFIED_IDENTITY`: identity, mapping or source IDs conflict.
- `INVALID_QUERY`: invalid numbers, unknown type or invalid bindings.

A query specifies identity, episode type and at least one of episode number,
absolute number or AniDB episode ID. All supplied constraints must match.
Numbers are positive integers; unknown season and absolute numbers remain None.
A regular AniDB episode is interpreted as OVA/ONA/MOVIE for those anime formats;
the original source record is retained. Other episode types are not merged.

`EpisodeBinding` supplies independently verified season and/or absolute numbers
for a specific AniDB episode ID, with nonempty evidence. The caller is responsible
for verifying that evidence. No inference from order, title, or related anime is
performed. Duplicate bindings are rejected. Bindings are scoped to the supplied
anime record. No automatic release-title or batch-file matching is implemented in
this gate. Unknown source numbering remains available in `episode_number_raw`;
an ID-only match can have a key with no numeric episode number.

Tests use the existing local AniDB fixture; no live API calls are made.
