# Working with process models

How to build a process model with NeqSim in a Claude, ChatGPT or Copilot session, change it, and pick it up again in a later session.

The simulation, sweeps, model versions and professional reports all come from NeqSim and its community agents and skills. This plugin adds only what is specific to the hosts: where a process is kept between sessions, and what to do when a host cannot show a page. A worked example is in [`examples/process-persistence`](../examples/process-persistence).

## Quick start for plugin users

The [user manual](../plugins/neqsim/USER_MANUAL.md) covers the same steps for someone new to the plugin, together with fluid calculations and troubleshooting. This page adds which NeqSim tool does what, what was tested and the known gaps.

You work with a process model by talking to Claude or ChatGPT in plain language. The plugin starts NeqSim in the session, builds the model, solves it and reports the result. The one thing you must do yourself is **keep the process file**, because the session is wiped when it ends.

### 1. Build and solve

> Use NeqSim to build a two-stage separation. Feed: 100,000 kg/hr at 50 °C and 60 bara with 70 mol% methane, 8% ethane, 5% propane, 1.5% i-butane, 2.5% n-butane, 1.5% n-pentane, 2% n-hexane, 7.5% nC10, 1.5% CO2 and 0.5% nitrogen. Use SRK. HP separator, a valve down to 10 bara, then an LP separator. Show the stream table and check the mass and energy balance.

Give temperatures, pressures (absolute, bara), flows with units, the composition and the equation of state. If something is missing, Claude should ask or say which assumption it made.

### 2. Change it and see what moved

> Lower the LP valve outlet pressure to 5 bara and show what changed.

> Show the LP pressure from 3 to 25 bara: gas rate, liquid rate and liquid temperature.

A change means editing the process definition and solving again. A sweep runs one input over a list of values in one go.

### 3. Save the process

> Save this process as a JSON file. Put it in my Google Drive in a folder called "NeqSim processes".

or, on any host:

> Give me the process definition as a file I can download.

Claude should say where the file went. Save again after every change you want to keep.

### 4. Resume in a later session

> Load the attached process file, run it again and tell me the final liquid rate. Last time it was 45,183 kg/hr.

Attach the file (or point to it in Drive or your project files). Claude rebuilds the model from it. With the same NeqSim version the numbers match. This plugin release uses NeqSim 3.32.0. The two-stage example gave the same numbers on 3.31.0 and 3.32.0.

### 5. Get a professional report

> Make a process study report for this model with the NeqSim process-study-report workflow.

Claude downloads NeqSim's report tool (one 18 MB folder from the NeqSim repository, at the revision this plugin pins), installs a few Python packages and runs it on your saved process. For the two-stage example this took about 9 seconds. You get:

- an A3 process flow drawing with equipment symbols and numbered streams (SVG, PNG and PDF), and a block flow diagram. Ask for colour, a larger sheet or one sheet if you want them,
- stream, composition and equipment tables (CSV and Excel),
- mass, component and energy balances,
- a Word report, and a validation report with 40 checks.

The report is labelled **SCREENING - basis not confirmed** until a person fills in and confirms the engineering basis (company, project, design criteria). Nothing is invented. Unknown fields read "unavailable - TO BE CONFIRMED". A PDF of the Word report needs Microsoft Word, which is normally not present in a cloud session.

### What to check every time

- The solver finished and there are no warnings.
- Mass balance and energy balance errors are tiny.
- For IEC 60534 gas valves, check `VALVE_XT_DEFAULT` and `xTFromDefault` on development runners. Identify inherited values as assumptions and obtain a trim-specific xT before relying on the sizing.
- Pressures make sense. NeqSim 3.32.0 fails the quality gate when a valve is set to raise pressure, but the status still reads `success`, so read the quality gate and look at the pressures yourself.
- Units are what you meant (bara, kg/hr, °C).
- The result is a model result. It is not validated against measurements.

### Check pump suction margin

For the NeqSim 3.32.0 runner, set `includeOperatingReport: true` and read
`operatingReport.equipment.<pump>.suctionCheck`. A negative `margin_m` means the
calculated available suction head falls short of the screening requirement.
A missing or unavailable margin needs review even when `qualityGate.verdict`
is `passed`.

With a core build containing [the pump suction warning change](https://github.com/equinor/neqsim/pull/6602),
`runProcess` reports a shortfall or an unavailable margin in the top-level
`warnings` and the quality gate. Look for `PUMP_NPSH_MARGIN`, or
`PUMP_CAVITATION` when `checkNPSH` is enabled. Request the operating report
when you also need the individual head and margin values. The core merge does
not change the runner bundled with this plugin release.

When these inputs are known, provide `suctionLiquidHeight` in metres and
`suctionLinePressureDrop` in bar. Use the actual elevation difference and
suction-line losses from the modelled installation. Without a vendor NPSH curve,
the required head is estimated for screening.

### What works where

| Host | Status |
| --- | --- |
| Claude | Building, solving, sweeps and saving the file to Google Drive were tested. A saved file was found and rebuilt with identical results. Which connectors you have depends on your account and organization |
| ChatGPT | Install from the built ZIP. Saving works by downloading the file and attaching it in the next chat. We have not tested process models in ChatGPT |
| Codex and Copilot | Not tested for process models |

A file in your own Drive, project files or git repository is the most reliable. Nothing is kept for you by the plugin.

## How it works

A cloud session is temporary. The container is wiped when it ends. So the user keeps one small text file: the **NeqSim process definition** (JSON with a `fluid` block and an ordered `process` list). It holds no results. Each session rebuilds and solves the model from it with NeqSim.

```json
{
  "fluid": {"model": "SRK", "temperature": 323.15, "pressure": 60.0, "mixingRule": "classic",
            "components": {"methane": 0.70, "ethane": 0.08, "propane": 0.05, "nC10": 0.075}},
  "process": [
    {"type": "Stream", "name": "feed", "properties": {"flowRate": [100000.0, "kg/hr"], "temperature": [50.0, "C"], "pressure": [60.0, "bara"]}},
    {"type": "Separator", "name": "HP separator", "inlet": "feed"},
    {"type": "ThrottlingValve", "name": "LP valve", "inlet": "HP separator.liquidOut", "properties": {"outletPressure": [10.0, "bara"]}},
    {"type": "Separator", "name": "LP separator", "inlet": "LP valve.outlet"}
  ]
}
```

Give component amounts as mole fractions that sum to 1. NeqSim normalizes other totals but warns. The full example is [`two-stage-separation.json`](../examples/process-persistence/two-stage-separation.json). If your process uses an E300 reservoir fluid file, the plugin can bundle the fluid decks with the process definition into one portable case file (`scripts/e300_case.py save`, `unpack`, `export` and `revise` in the session skill folder). Keep that case file instead of the bare JSON, because it carries the full fluid data and so needs the same approved storage. NeqSim supports many more equipment types, recycles, columns and several equations of state. Use `getExample` in the MCP server for templates, and the [`process-model`](https://github.com/equinor/neqsim/blob/3eb7bc7b872ec86e9bfd05b3aa272f3ee6790cc4/.github/agents/process-model.agent.md) agent and [`neqsim-process-modeling`](https://github.com/equinor/neqsim/blob/3eb7bc7b872ec86e9bfd05b3aa272f3ee6790cc4/.github/skills/neqsim-process-modeling/SKILL.md) skill for building a model from plant or PVT data.

## Which NeqSim tool does what

All of these are tools of the NeqSim MCP server the plugin starts in the session. Check the tool list with `python scripts/mcp_stdio.py --list` and a tool's inputs with `--describe TOOL`.

| Task | NeqSim tool | Tested here (NeqSim 3.32.0 unless a row says otherwise) |
| --- | --- | --- |
| Build and solve a process definition | `runProcess` | Yes. The reply for the two-stage example equals the direct Java API report exactly |
| Change an input and re-solve | Edit the JSON, run `runProcess` again | Yes |
| What-if sweep over one or more inputs | `runParametricStudy` | Yes. Address like `LP valve.outletPressure`, output like `LP separator.liquidOut.flowRate` |
| Compare two or more cases | `compareProcesses` | No |
| Follow a process over time | `runDynamic` with a `boundarySchedule` for the feed | Yes. NeqSim's public three-stage example ran with its documented feed disturbance: the high-pressure trip acted at 2.0 s and the inlet valve closed at 4.0 s. The two-stage example ran at constant feed. With a 10% feed ramp it gave 1,620 bara with a `passed` quality gate, because it has no outlet valves, and a 20% step did not converge |
| Edit a model inside a running server | `manageSession` (`create` with `processJson`, `modify`, `run`, `getValues`) | Yes. Lowering the LP valve to 5 bara gave the same 43,570.1 kg/hr as the edited JSON. The session is lost with the server, so keep the JSON |
| Keep model versions within a server run | `manageModel` (`register`, `revise`, `list`) | Yes. A registered model ran by its `modelId`, and after `revise` to 5 bara the same id gave 43,570.1 kg/hr. `get` and the other actions were not run. Models live in the running server, not between sessions |
| Save and load a solved state to files | `manageState` | Not tested. It writes to a folder inside the session, which is lost with the session |
| Quick flowsheet sketch and table | `generateVisualization` | Partly. With `type` `flowsheet`, an `equipment` list and `connections` it returns Mermaid text for the topology. It does not read a process definition, and passing one gives an empty diagram. With `type` `propertyTable`, `headers` and `rows` it returns an HTML table. How a host displays them was not tested |
| Equipment list with size, weight and cost (screening) | `EquipmentList` (`neqsim.process.costestimation.equipmentlist`), from the Java API or JPype | Yes, on a 20-unit process on 3.31.0. Lists vessels, exchangers and compressors; valves as bulk items; `TwoFluidPipe`, mixers and splitters are not listed. See the mechanical-design agent |
| **Professional process report** | [`process-study-report`](https://github.com/equinor/neqsim/blob/3eb7bc7b872ec86e9bfd05b3aa272f3ee6790cc4/.github/skills/process-study-report/SKILL.md) agent and skill (`neqsim_cli.py process-report`) | Yes, on the two-stage example. 13 of 13 balances passed, 38 of 40 checks passed, 2 warnings (draft basis, unverified standards list), 0 failures |

### Changing a model

Edit the process definition (for example `outletPressure` of `LP valve` from 10 to 5 bara) and run it again. For several values at once, use `runParametricStudy` with one sweep and the outputs you want. A three-point sweep of the LP pressure (3, 5 and 10 bara) gave final liquid of 42,356.5, 43,570.1 and 45,183.5 kg/hr.

`manageSession` can also hold the model in the running server. In 3.32.0 a session created from the two-stage definition kept its four units, and `modify` of `LP valve.outletPressure` to 5 bara re-ran it and gave 43,570.1 kg/hr, the same as the edited JSON. (In 3.31.0 `modify` failed with "Unit not found".) The session ends with the server, so the saved JSON is still the record.

### Reports

The plugin's PFD preview uses the same JAR as the local MCP session when the runner is
already in the cache or set with `NEQSIM_MCP_JAR`. It requires JPype and the report packages
listed below. If the runner is missing, the preview reports the installed wheel version it uses.

For a report a person will review, use NeqSim's `process-study-report` workflow. It is NeqSim's own, so the plugin does not duplicate it. What we ran, tested on NeqSim 3.32.0 and the pinned NeqSim revision `1c7032b`:

```sh
# one-time, in a scratch folder: fetch only the report tool (about 18 MB)
git init report-tool && cd report-tool
git remote add origin https://github.com/equinor/neqsim
git sparse-checkout init --cone && git sparse-checkout set devtools
GIT_LFS_SKIP_SMUDGE=1 git fetch --depth 1 --filter=blob:none origin 3eb7bc7b872ec86e9bfd05b3aa272f3ee6790cc4
GIT_LFS_SKIP_SMUDGE=1 git checkout FETCH_HEAD
pip install python-docx matplotlib pymupdf openpyxl pyyaml neqsim==3.32.0

# run it on your saved process definition
PYTHONPATH=devtools python devtools/neqsim_cli.py process-report process.json --out report --no-word
```

It writes a Word report, a validation report, process and block flow drawings and data tables under `report/`. Edit `report/inputs/basis.yaml` and rerun with `--basis` to confirm the basis. Check the validation report. A clean report does not prove the design is right. In 3.32.0 it does fail a valve that raises pressure (check `EQ-VALVE-DP`, "Valve outlet pressure does not exceed inlet pressure"), which earlier releases passed with warnings. A quick table from `runProcess` is a screening result.

### Things seen on a larger process

The notes below come from two processes. The first was tested on NeqSim 3.31.0: 20 units with a well stream, `TwoFluidPipe` flowline, choke, parallel HP separators, stabilizer column, recompressors, parallel compressors, coolers and scrubbers. The second was tested on 3.32.0: a 22-unit train of separators, heaters, valves, a cooler and a compressor built on the two-stage feed. Each note says which one it is from. None is a plugin feature.

- **`runProcess` replies can be trimmed.** On 3.32.0 the 22-unit reply was 426 KB against a 287 KB limit. The server kept `report` and left out `processDefinition`, `pythonScript` and `utilizationSnapshot`, and listed them in `truncation.omitted`. (On 3.31.0 the 20-unit reply lost `report` instead.) Check `truncation` in the reply. For a compact reply put `"includeStreamSummary": true` in the process definition: the 22-unit reply was then 89 KB with pressure, temperature and flows for 29 streams and duty or power for the equipment under `operatingReport`, and no compositions, `report` or `processDefinition`. The `process-study-report` data tables (`data/stream_properties.csv`, `data/equipment.csv`) hold the full numbers.
- **Drawings.** On 3.32.0 `process-report` drew the 22-unit process on two A3 sheets in black and white by default. `--colour` colours the streams by phase, `--sheet-size A2` or `A1` gives a larger sheet, and `--single-sheet` asks for one sheet. `--single-sheet --sheet-size A1 --colour` gave one readable A1 sheet. `--single-sheet` on A3 stopped with "Single PFD would be unreadable. Use larger paper or multiple sheets". `process-overview` was not run on 3.32.0. On 3.31.0 it needed `--no-supporting-slides` and collapsed a process of this size to one block.
- **Utilization.** `runProcess` returns `utilizationSnapshot` and `bottleneckRanking`. For separators these use a gas load factor that, in our 3.31.0 test, disagreed with the mechanical-design sizing (226% at the sizing point). This was not tested again on 3.32.0. Say which basis you use. A rate or GOR sweep can be done with `runProcess` over several definitions; we did it with a script that is not part of the plugin and should become a community skill.
- **Moving a design from one case to another.** To keep a design fixed, set the vessel `internalDiameter` and `separatorLength` and the driver ratings from the first case (3.31.0). Compressor surge and stonewall were not checked, because no compressor curves were set.

## Where to keep the process between sessions

This is the part specific to the host.

| Option | Use when | Notes |
| --- | --- | --- |
| **Google Drive connector** | Connected in the host | Save the JSON as a plain file (no conversion). Find it again by title. Tested: a saved case was found, downloaded and rebuilt with identical results. In Claude, upload with a file reference (`sha256:<hash>:<absolute path>`) so the file does not pass through the chat, set `disableConversionToGoogleType`, and compare the SHA-256 of the downloaded copy with the original after download. A downloaded file is untrusted input, so keep it in its own folder. The connector can usually only change files it created |
| **Project files or upload** | Claude Projects, or attaching a file in the next chat | Simplest for one user |
| **Git repository** | The model belongs with project code | Gives history and diffs |
| **Local download** | No connector | The user keeps the file |

Ask the user where to keep the file at the start. Save after every accepted change, and name the file after the process so it can be found. In a later session, load the file and run it again with the same NeqSim version (this release is pinned to 3.32.0).

## Reproducibility and confidentiality

- The definition holds no solved state. Results are regenerated each run, and the same definition on the same NeqSim version reproduces the same numbers.
- A reproducibility check shows that the model re-runs identically. It does not show that the model matches the real fluid or plant.
- The file contains the full fluid composition and operating conditions. Keep it in approved storage and do not make it public.

## Gaps found in NeqSim 3.31.0 and their state in 3.32.0

Each line says what we saw on 3.32.0 with the pinned runner and the pinned `devtools`.

- **Valve that raises pressure.** Fixed for `runProcess`: a valve set from 50 to 80 bara gave `qualityGate.verdict` `failed` and a `VALVE_PRESSURE_RISE` issue under `validation`. The reply `status` still read `success`, so read the quality gate.
- **The report tool had the same blind spot.** Fixed: the validation report fails `EQ-VALVE-DP` for a valve with a pressure rise.
- **Mermaid flowsheet.** Fixed: the text no longer has the empty "Feed" node. Only nodes of type `Stream` get a style line.
- **`manageSession` from a process definition.** Fixed: the session keeps its equipment, and `modify` and `run` work (above).
- **Mole-fraction warning.** Unchanged and correct: components given as percentages give a `COMPOSITION_SUM` warning under `validation.issues`, because NeqSim normalizes them. Give mole fractions that sum to 1.
- **Utilization basis.** Not tested again. Separator utilization from the gas load factor disagreed with the sizing basis on 3.31.0.
- **`runProcess` reply size.** Improved: a 22-unit reply is still trimmed, but `report` is kept and `includeStreamSummary` gives a compact reply (above).
- **PFD sheets.** Fixed: `--colour`, `--sheet-size` and `--single-sheet` exist (above). The default is still A3 in black and white.
- **Dynamic runs.** New finding: `runDynamic` reported `passed` for a model whose pressure rose from 60 to 1,620 bara (above). Read the trends.
- **Compressor map with `useCompressorChart: true` and no curves.** Still open: it fails with only "Failed to run unit operation". Unsupported chart keys now give a warning, and screening maps can be generated (see [compressor curves](../plugins/neqsim/skills/neqsim/references/compressor-curves.md) in the session skill).

Issues for these (filed in `EvenSol/NeqSim-Colab` because `equinor/neqsim` was not reachable): [#234](https://github.com/EvenSol/NeqSim-Colab/issues/234) valve pressure, [#235](https://github.com/EvenSol/NeqSim-Colab/issues/235) `manageSession`, [#236](https://github.com/EvenSol/NeqSim-Colab/issues/236) Mermaid node, [#238](https://github.com/EvenSol/NeqSim-Colab/issues/238) PFD sheets and colour, [#239](https://github.com/EvenSol/NeqSim-Colab/issues/239) `runProcess` size, [#240](https://github.com/EvenSol/NeqSim-Colab/issues/240) utilization basis. Move them to `equinor/neqsim` when access is available. The issues were written against 3.31.0. Check each against the list above before acting on it.

## Choosing a view in the host

| Host capability | Deliverable |
| --- | --- |
| Local interactive HTML | Open the trusted self-contained report with diagram and stream table together. Verify matching tags. |
| Attachments with scripts blocked | Return the offline HTML, a static SVG or PNG and a CSV of the same run. |
| Text only | Show a compact table of stream ID, temperature, pressure and mass flow with units. Link available artifacts. |

Use the same solved case revision and timestamp for every view. A saved page
is a snapshot. After changing the case, rerun it and replace both views.
When the server omits fields, retrieve those values before drawing. Mark
assumed positions, unsized lines and unknown properties explicitly. Only call
geometry to scale when the dimensions, axes and units have been checked.

## Ready-made cases and your own

The [process library](../plugins/neqsim/skills/neqsim/library/README.md) holds tested process definitions to start from and a private layer for your own. `python scripts/library.py run NAME --set "UNIT.property=value:unit"` runs a case with a change and writes the process as run, the result and a draw.io drawing of that process. `library.py save` and `library.py add` store a process in your private folder (`~/.neqsim-library`, or `NEQSIM_LIBRARY_USER`), marked confidential until you say otherwise. This is the place to keep a process between sessions without a cloud store, but the folder must be in approved storage because it holds the full fluid composition.
