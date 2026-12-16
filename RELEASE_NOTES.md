# NeqSim plugin 0.1.14

This release adds portable E300 process transfer and refreshed workflow routing. The Java MCP runner and Python wheel remain at NeqSim 3.31.0.

## Changes

- Qualify equivalent compact JSON and XML E300 cases on relevant pull requests, merged `main` pushes and manual dispatch. Retained evidence identifies the exact plugin commit and workflow run; the runner remains a candidate artifact, not an official release.
- Find nine additional community study workflows in the pinned catalog. The community skills revision is `aecd55b6`.
- Bundle an E300 process with its decks using the [process guide](docs/process-models.md). For 3.31.0, use `scripts/e300_case.py unpack` to restore the native project. Use `run --inline-e300` only with a runner that accepts inline deck text and checksums.
- Verify a retrieved wet-gas case using either the session plugin or the full packs. Use the [0.1.13 reference and checksum](benchmarks/README.md) for local checks. Use a fresh trial ID for client transfer tests.
- See the [Volve characterization](examples/fluid-characterization/) and [Norwegian gas network](examples/norwegian-gas-network/) examples in the repository.

## Upgrade

Replace the session plugin with `neqsim.zip`, or update both `neqsim` and `neqsim-community` from `neqsim-public-packs.zip`. The standalone `neqsim-gas-water-study.zip` includes both archives. Keep older replay files with their original plugin and source revisions. Changing the version in a saved file invalidates its checksum.
