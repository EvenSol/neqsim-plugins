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

1. **Check what already exists.** List the MCP tools (`python scripts/mcp_stdio.py --list`, `--describe TOOL`), inspect the pinned NeqSim library (server 4.0.0-alpha.1, wheel 3.32.0), and search the catalog (`python scripts/catalog.py "keywords"`). Prefer an existing tool, agent or skill and test it first. Also check upstream `equinor/neqsim` master (a shallow clone): a feature or fix may exist there but not in the pinned release, and a gap that only exists in 3.32.0 is a guidance item below, not an upstream bug.
2. **Say where it belongs.** State in your reply which row of the table the change falls in and why.
3. **If it belongs upstream,** describe the change for NeqSim or the community repository (an issue or pull request text). Do not open a pull request or issue unless the user asks. Do not write the same logic here as a permanent substitute.
4. **If a temporary workaround here is unavoidable,** keep it small, label it in code and docs as temporary with the upstream gap it covers, and say how to remove it once NeqSim has the feature.

## Other rules

- Report what was tested and what was not. Do not describe an untested tool, agent or skill as working.
- Pin behavior claims to the NeqSim release the plugin targets (currently the 4.0.0-alpha.1 server and the 3.32.0 Python wheel).
- Do not create a pull request unless the user explicitly asks.
- Keep saved process files and reports out of shared or public storage unless the user says it is approved. They contain the full fluid composition.
- Develop on the branch named in the session instructions and push there only.

## Known upstream gaps (NeqSim 3.32.0)

Cover these with guidance in the skill, not with plugin code, until fixed upstream. Each was tested with the pinned 3.32.0 runner or the pinned `devtools` unless it says otherwise. They have not all been retested on the 4.0.0-alpha.1 server that the plugin now runs:

- `useCompressorChart: true` with no map fails with a generic "Failed to run unit operation". Unsupported `compressorChart` keys (`speedCurves`, `curves`) are ignored but now give a warning that names them. A screening map can be generated with `compressorChart.generate` (an object) or `compressorChart.template`. It is no vendor curve.
- `runProcess` replies for flowsheets of about 20 units are still trimmed. In 3.32.0 `report` is kept and `processDefinition`, `pythonScript` and `utilizationSnapshot` are omitted. Check `truncation`, or set `includeStreamSummary` in the process definition for a compact reply.
- A valve set to raise pressure now fails the `runProcess` quality gate (`VALVE_PRESSURE_RISE`) and the `process-study-report` validation (`EQ-VALVE-DP`), but the `runProcess` `status` still reads `success`. Read `qualityGate` and `validation`.
- `runDynamic` can report `passed` for a result that is not physical. 4.0.0-alpha.1 gives a gate warning for large pressure excursions and saturated controllers, but do not rely on the gate alone. A two-stage model without outlet valves went from 60 to 1,620 bara after a 10% feed ramp, and a 20% feed step stopped with a convergence error. NeqSim's own three-stage example ran with its documented disturbance. Tell the user to read the trends and to prepare the model for dynamics.
- Component amounts given as percentages give a "sum is 100" warning. The warning is correct (NeqSim normalizes them), so give mole fractions that sum to 1.
- Separator utilization from the gas load factor disagreed with the sizing basis on 3.31.0 (see `docs/process-models.md`). Not tested again on 3.32.0, so state which basis a utilization study uses.
- The PFD sheets from `process-report` are A3 and black and white by default. Use `--colour`, `--sheet-size A2` or `A1` and `--single-sheet` when a coloured or one-page drawing is requested. Label any composite as not a controlled drawing.
- Report which characterization parameters are measured, assumed or tuned, and keep a hold-out check (see `examples/fluid-characterization/`). The Whitson gamma model needs `gamma_alpha` and `gamma_eta_g_mol` from the user. Never assume them.
- The `surf-study` toolkit (devtools `1c7032b`) ran its demo, a production-only variant of it without templates, and a satellite tie-in with a ring, parallel lines and a structure per well, with drawings and a report. It binds injection wells as liquid water only, and its specification check now refuses a gas injection or gas lift fluid, so such a line cannot be studied. In the satellite tie-in two sheets (network schematic and process flow) failed the toolkit's own layout check with a label overlap, which sets readiness to `NOT_READY` although the calculation checks pass, and a missing `umbilical.spare` stopped the report step without a finding. A study with no `umbilical` block stops at once with a `KeyError`, so always give one. Say so before a SURF study and give dataset tables if a drawing fails (see `docs/surf-studies.md`, [NeqSim-Colab #450](https://github.com/EvenSol/NeqSim-Colab/issues/450) and [NeqSim-Colab #527](https://github.com/EvenSol/NeqSim-Colab/issues/527)).
- `ThermodynamicOperations.dewPointPressureFlash()` returned a spurious 1.63 bara for a lean wet gas at 110 C whose upper dew point is about 147.9 bara (TP-flash bisection and `calcPTphaseEnvelope` agree). Use a TP-flash scan for the upper dew point and check it against the envelope ([NeqSim-Colab #535](https://github.com/EvenSol/NeqSim-Colab/issues/535)). Upstream master not checked.
- `pvtsimulation.simulation.SeparatorTest` on a gas returned GOR 0 and a meaningless Bo with no warning. Use an explicit stage-flash train for a CGR ([NeqSim-Colab #536](https://github.com/EvenSol/NeqSim-Colab/issues/536)). Upstream master not run.
- `characterizeFluid` needs a bubble point and fails for gases and condensates (see the skill's lab-report section).

Fixed in 3.32.0 (tested here, guidance removed): the Mermaid flowsheet no longer adds a stray "Feed" node, a `manageSession` session created from a process definition can be modified and run, the Pedersen plus-fraction model accepts a plus fraction named `C10+` or `C7+` ([NeqSim-Colab #250](https://github.com/EvenSol/NeqSim-Colab/issues/250)), and `scripts/e300_case.py run --inline-e300` works with the pinned runner.
