# Where code and content go

This repository is the NeqSim **plugin for Claude, ChatGPT and Copilot**. It is a thin layer. Most work belongs in NeqSim or in the community agents and skills. Before writing any code, script, workflow or documentation, decide where it belongs using the rule below, and say where you put it and why.

## The rule

| If the change is... | It goes in | Not here |
| --- | --- | --- |
| Engineering or physics: models, equipment, solvers, validation checks, process JSON format, MCP tools, report generation, parametric studies, state or model management | **NeqSim** (`equinor/neqsim`) | Do not reimplement it in plugin scripts |
| A reusable engineering workflow or agent/skill instruction: PVT, process studies, reports, field studies | **NeqSim core agents and skills**, or **NeqSim Community Agents / Community Skills** | The plugin links to them through the pinned catalog. It does not copy them |
| Specific to the hosts (Claude, ChatGPT, Copilot): plugin manifests and packaging, starting the MCP server in the session, runner pinning, where a process file is kept between sessions (Drive, project files, git), what to do when a host cannot show a page, confidentiality guidance for host storage, listing metadata | **This repository** | |

When in doubt, it belongs upstream. This repository keeps only what would make no sense outside a Claude, ChatGPT or Copilot session.

## Before you write anything

1. **Check what already exists.** List the MCP tools (`python scripts/mcp_stdio.py --list`, `--describe TOOL`), inspect the pinned NeqSim 3.31.0 library, and search the catalog (`python scripts/catalog.py "keywords"`). Prefer an existing tool, agent or skill and test it first. Also check upstream `equinor/neqsim` master (a shallow clone): a feature or fix may exist there but not in the pinned release, and a gap that only exists in 3.31.0 is a guidance item below, not an upstream bug.
2. **Say where it belongs.** State in your reply which row of the table the change falls in and why.
3. **If it belongs upstream,** describe the change for NeqSim or the community repository (an issue or pull request text). Do not open a pull request or issue unless the user asks. Do not write the same logic here as a permanent substitute.
4. **If a temporary workaround here is unavoidable,** keep it small, label it in code and docs as temporary with the upstream gap it covers, and say how to remove it once NeqSim has the feature.

## Other rules

- Report what was tested and what was not. Do not describe an untested tool, agent or skill as working.
- Pin behavior claims to the NeqSim release the plugin targets (currently 3.31.0).
- Do not create a pull request unless the user explicitly asks.
- Keep saved process files and reports out of shared or public storage unless the user says it is approved. They contain the full fluid composition.
- Develop on the branch named in the session instructions and push there only.

## Known upstream gaps (NeqSim 3.31.0)

Cover these with guidance in the skill, not with plugin code, until fixed upstream:

- No check that a valve lowers pressure, so a valve set to raise pressure passes with no warning. This holds for `runProcess` and for the `process-study-report` validation.
- Process JSON compressor maps in 3.31.0 read only `speeds`, `flows`, `heads`, `polytropicEfficiencies`, `surgeCurve` and `stoneWallCurve`. Any other `compressorChart` key (`speedCurves`, `curves`, `generate`, `template`) is ignored with no warning, and `useCompressorChart: true` with no map fails with a generic "Failed to run unit operation". NeqSim master (checked at `b24df3a` by reading the JSON builder and docs, not run) warns on unsupported keys, can generate a screening map (`generate`, `template`) and guards empty maps. Guidance is in the skill; remove it when the pin moves past a release that has them.
- The Mermaid flowsheet from `generateVisualization` adds a stray empty "Feed" node.
- A `manageSession` session created from a process definition cannot be modified (`modify` fails with "Unit not found", and `run` empties the session).
- Component amounts given as percentages give a "sum is 100" warning. The warning is correct (NeqSim normalizes them), so give mole fractions that sum to 1.
- Separator utilization from the gas load factor disagrees with the sizing basis (see `docs/process-models.md`), so state which basis a utilization study uses.
- `runProcess` replies for flowsheets of about 20 units are truncated and omit `report`. Check `truncation` and use the report toolkit tables.
- The PFD sheets from `process-report` are A3 only and black and white. Say so when a one-page or coloured drawing is requested, and label any composite as not a controlled drawing.
- The Pedersen plus-fraction model fails when the plus fraction is named `C10+` or `C7+` (index or number-format error). Name it `C10` (see [NeqSim-Colab #250](https://github.com/EvenSol/NeqSim-Colab/issues/250)). Report which characterization parameters are measured, assumed or tuned, and keep a hold-out check (see `examples/fluid-characterization/`).
- The `surf-study` toolkit (devtools `d9957c3`) solved the production networks we tried (its demo and a satellite tie-in with a ring and parallel lines), but binds injection wells as liquid only, so a gas injection or gas lift line does not converge. Its drawings and report run only for a layout like its demo (template structures, a water injection service, the demo's node names). Its specification check does not catch any of this. Say so before a SURF study and give dataset tables when the drawings fail (see `docs/surf-studies.md` and [NeqSim-Colab #450](https://github.com/EvenSol/NeqSim-Colab/issues/450)).
