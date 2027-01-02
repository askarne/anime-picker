# Repository Consolidation Record

**Audit date:** 2027-01-01  
**Canonical branch:** `main`  
**Canonical application:** `gate5/anime-picker-v7-alpha/`

## Decision

The repository is already consolidated on `main`. Keep one active application tree, one expanded documentation tree, and immutable source archives. Do not copy old branch snapshots into the active application and do not merge the historical branches merely to combine their names.

## Canonical layout

- `gate5/anime-picker-v7-alpha/` — the only active V7 application, provider adapters, UI, tests, fixtures, scripts, and gate specifications.
- `docs/` — expanded technical documentation, source register, engineering audit/history, architecture roadmap, source inventory, and wiki references.
- `docs/history/PROCESS.txt` — chronological engineering process record.
- `archives/releases/` — immutable V5.8.15 and Gate 5 release archives.
- `archives/documentation/` — original complete technical documentation ZIP.
- `.github/workflows/` — repository validation and documentation/archive organization workflows.

The ZIP archives are intentional historical originals; they are not second active source trees. The expanded documentation under `docs/` is the searchable working copy.

## Branch audit

GitHub compare against `main` reports every listed development branch as **0 commits ahead** and behind `main`. Therefore none contains a commit that must be merged into `main` to preserve its Git history.

| Branch | Commits ahead of main | Behind main | Disposition |
|---|---:|---:|---|
| `feat/source-metadata-expansion` | 0 | 240 | Historical; no unique commits |
| `fix/episode-quality-size-selection` | 0 | 377 | Historical; no unique commits |
| `fix/provider-recovery-2026` | 0 | 21 | Historical; no unique commits |
| `fix/verification-hardening-2027` | 0 | 7 | Historical; no unique commits |
| `gate6/release-discovery-ranking` | 0 | 567 | Historical; no unique commits |
| `gate7/anidb-live-episode-resolution` | 0 | 386 | Historical; no unique commits |
| `gate7/ui-integration` | 0 | 406 | Historical; no unique commits |

This is a commit-ancestry finding, not a claim that old branch working trees are byte-for-byte identical to `main`. Their snapshots are older. The canonical V7 tree and its current tests/specifications are retained on `main`.

## Pull request #3

PR #3, **Fix release verification and preserve season evidence**, is still Draft/open and targets `fix/provider-recovery-2026`. Its head commit is already an ancestor of `main`; the branch comparison confirms it is behind `main` with no unique commits. Do not merge this PR as a way to update `main`: its changes are already in the canonical history. Keep the PR as a historical review record until its owner decides to close it.

The PR describes regression coverage for partial batches, non-episode extras, AniRena MAL identity reasons, and unknown provider-season context. Its body also records the remaining production deployment review; passing CI is not production sign-off.

## Preservation rules

1. Make future application changes on a fresh branch from `main`.
2. Keep V5/V6/V7 release ZIPs as archives; never unpack an old archive over the active V7 tree.
3. Edit expanded documentation in `docs/`; update the matching index entry in `docs/INDEX.md`.
4. Do not delete historical branches or close PR #3 as part of this consolidation. First verify that no unpushed local work or external references depend on them.
5. Treat local untracked files separately. In particular, do not commit generated `*.egg-info/` metadata unless the packaging policy explicitly requires it.

## Verification evidence

- GitHub default branch is `main`.
- Recursive `main` tree contains one active application under `gate5/anime-picker-v7-alpha/`, expanded docs under `docs/`, and the release/documentation archives under `archives/`.
- The documentation/archive organization workflow completed successfully on 2027-01-01.
- Branch comparisons against `main` returned zero commits ahead for all seven development branches listed above.
