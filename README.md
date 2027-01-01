# Anime Picker

## Active application

The current application is in [gate5/anime-picker-v7-alpha](gate5/anime-picker-v7-alpha/).
See its [README](gate5/anime-picker-v7-alpha/README.md) for setup and execution.

From the repository root:

```sh
cd gate5/anime-picker-v7-alpha
bash run-linux.sh
```

## Repository layout

- `gate5/anime-picker-v7-alpha/` — active application, tests, scripts and application specifications.
- `docs/` — technical documentation, source inventory and engineering audit.
- `docs/history/` — historical process records.
- `archives/releases/` — original release archives, retained for reference.
- `archives/documentation/` — original documentation archives.
- `.github/workflows/` — CI and historical import workflows.

## Documentation

- [Documentation index](docs/INDEX.md)
- [Engineering audit](docs/ANIME_PICKER_ENGINEERING_AUDIT_2026-12-27.md)
- [Engineering history](docs/ANIME_PICKER_ENGINEERING_HISTORY_AR.md)
- [V7 architecture and roadmap](docs/ANIME_PICKER_V7_ARCHITECTURE_AND_ROADMAP.md)
- [Source integration inventory](docs/SOURCE_INTEGRATION_INVENTORY.md)

The active application is the expanded Gate 5 / V7 alpha tree, not the archived release.
Run the application tests from its directory with `python -m pytest -q`.
