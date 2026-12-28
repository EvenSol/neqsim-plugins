# NeqSim plugin 0.1.21

Refresh to NeqSim 3eb7bc7, Community Agents 917fa83 and Community Skills
4942ca4. The 149 agents and 326 skills include a new reservoir-to-topside
3D illustration workflow and updated subsea views. The core instructions now cover
vented tanks and unsupported equipment in DEXPI imports.

Use development mode to carry the full characterized E300 feed into runPVT
and to identify inherited xT values in IEC gas valve reports. The standard
release and historical replay runners have not changed. Check the advertised
inputs before using these features.

# NeqSim plugin 0.1.20

Development mode starts on hosts that refuse the GitHub API or rate limit the
Maven download. It then reads the master commit with `git ls-remote` and builds
with an installed `mvn`, and says so on stderr. Stable mode is unchanged.

# NeqSim plugin 0.1.19

Choose stable or development for local MCP calculations. Stable checks the
latest non-prerelease runner against GitHub's asset digest. Development builds
the current NeqSim master and checks the packaged classes before caching the
runner. Both report the runner identity and stop on selection failure.
The session and public packs include the Python stdio entry point. Existing
replay commands, Java launcher and direct Python calculations are unchanged.

# NeqSim plugin 0.1.18

The session and public packs now share 149 agents and 325 skills from NeqSim
8cd5fd6, Community Agents 917fa83 and Community Skills 625e3fb. The catalog
uses the new neqsim-java-rules skill in place of neqsim-java8-rules.

Try “Design a 3D process plant”, “Check an onshore pipeline hydrotest” or
“Edit my engineering report”. Each request selects a specialist and its
required skills. A simple 3D illustration still uses the illustration workflow.

The published MCP runner remains 4.0.0-alpha.1 and the Python wheel remains
3.32.0. Check method availability before using a workflow that depends on
newer NeqSim code. Replace both packs together to keep source revisions aligned.

# NeqSim plugin 0.1.17

This update moves the MCP server to NeqSim 4.0.0-alpha.1, a prerelease. The Python wheel stays at 3.32.0, because no 4.0.0 wheel is published. The workflow catalog and source revisions are the same as in 0.1.16.

## Changes

- Run the NeqSim 4.0.0-alpha.1 MCP server, checked against SHA-256 `943d0ac23ecdf5878e5d1839855e50eb8c82df99737526f7dc3fd34797b56b81`. It was built from equinor/neqsim commit `ae67a8b96b` on 2026-12-26, which is later than the `v4.0.0-alpha.1` tag.
- Pin the server and the Python wheel separately. The direct Python route and the server can now give different numbers, so state which one a result comes from.
- Add an LP suction scrubber to the three-stage separation case. The new server found 0.70 mass% liquid at the LP compressor inlet, which 3.32.0 did not report.
- Update the CO2-rich fluid reference density from 707.73 to 705.60 kg/m3. The server now uses measured interaction parameters for CO2 with oxygen and argon.

## Changed behaviour

- Many calculations are corrected since 3.32.0, so results can differ. Compare before you continue an existing study.
- `runDynamic` now gives a gate warning for large pressure excursions and saturated controllers. The three-stage trip case and the two-stage feed-ramp case get this warning, and 3.32.0 passed both.
- Saved E300 cases and replay files from earlier versions are tied to their original plugin and server version. Create them again to use them here.

The limits listed for 3.32.0 in the 0.1.16 notes have not all been retested on this server.

## Upgrade

Replace the session plugin with `neqsim.zip`, or update both `neqsim` and `neqsim-community` from `neqsim-public-packs.zip`. The standalone `neqsim-gas-water-study.zip` includes both archives. Install `neqsim==3.32.0` for the direct Python route.
