# Working with process models

How to build a process model with NeqSim in a Claude, ChatGPT or Copilot session, change it, and pick it up again in a later session.

The simulation, sweeps, model versions and professional reports all come from NeqSim and its community agents and skills. This plugin adds only what is specific to the hosts: where a process is kept between sessions, and what to do when a host cannot show a page. A worked example is in [`examples/process-persistence`](../examples/process-persistence).

## Quick start for plugin users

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

Attach the file (or point to it in Drive or your project files). Claude rebuilds the model from it. With the same NeqSim version the numbers match. This plugin release uses NeqSim 3.31.0.

### 5. Get a professional report

> Make a process study report for this model with the NeqSim process-study-report workflow.

Claude downloads NeqSim's report tool (one 18 MB folder from the NeqSim repository, at the revision this plugin pins), installs a few Python packages and runs it on your saved process. For the two-stage example this took about 10 seconds. You get:

- an A3 process flow drawing with equipment symbols and numbered streams (SVG, PNG and PDF), and a block flow diagram,
- stream, composition and equipment tables (CSV and Excel),
- mass, component and energy balances,
- a Word report, and a validation report with 39 checks.

The report is labelled **SCREENING - basis not confirmed** until a person fills in and confirms the engineering basis (company, project, design criteria). Nothing is invented. Unknown fields read "unavailable - TO BE CONFIRMED". A PDF of the Word report needs Microsoft Word, which is normally not present in a cloud session.

### What to check every time

- The solver finished and there are no warnings.
- Mass balance and energy balance errors are tiny.
- Pressures make sense. NeqSim does not warn when a valve is set to raise pressure, so look at the pressures yourself.
- Units are what you meant (bara, kg/hr, °C).
- The result is a model result. It is not validated against measurements.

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

Give component amounts as mole fractions that sum to 1. NeqSim normalizes other totals but warns. The full example is [`two-stage-separation.json`](../examples/process-persistence/two-stage-separation.json). If your process uses an E300 reservoir fluid file, the plugin can bundle the fluid decks with the process definition into one portable case file (`scripts/e300_case.py save`, `unpack`, `export` and `revise` in the session skill folder). Keep that case file instead of the bare JSON, because it carries the full fluid data and so needs the same approved storage. NeqSim supports many more equipment types, recycles, columns and several equations of state. Use `getExample` in the MCP server for templates, and the [`process-model`](https://github.com/equinor/neqsim/blob/d9957c3fe5cad6a209326be03cb62c761425e4e7/.github/agents/process-model.agent.md) agent and [`neqsim-process-modeling`](https://github.com/equinor/neqsim/blob/d9957c3fe5cad6a209326be03cb62c761425e4e7/.github/skills/neqsim-process-modeling/SKILL.md) skill for building a model from plant or PVT data.

## Which NeqSim tool does what

All of these are tools of the NeqSim MCP server the plugin starts in the session. Check the tool list with `python scripts/mcp_stdio.py --list` and a tool's inputs with `--describe TOOL`.

| Task | NeqSim tool | Tested here (NeqSim 3.31.0) |
| --- | --- | --- |
| Build and solve a process definition | `runProcess` | Yes. Matches direct Java API results exactly |
| Change an input and re-solve | Edit the JSON, run `runProcess` again | Yes |
| What-if sweep over one or more inputs | `runParametricStudy` | Yes. Address like `LP valve.outletPressure`, output like `LP separator.liquidOut.flowRate` |
| Compare two or more cases | `compareProcesses` | No |
| Keep model versions within a server run | `manageModel` (`register`, `revise`, `get`, `list`) | Register only. Models live in the running server, not between sessions |
| Save and load a solved state to files | `manageState` | Not tested. It writes to a folder inside the session, which is lost with the session |
| Quick flowsheet sketch and table | `generateVisualization` | Partly. It returns a Mermaid diagram that renders (topology only, with a stray empty "Feed" box) and an HTML table. How a host displays them was not tested |
| Equipment list with size, weight and cost (screening) | `EquipmentList` (`neqsim.process.costestimation.equipmentlist`), from the Java API or JPype | Yes, on a 20-unit process. Lists vessels, exchangers and compressors; valves as bulk items; `TwoFluidPipe`, mixers and splitters are not listed. See the mechanical-design agent |
| **Professional process report** | [`process-study-report`](https://github.com/equinor/neqsim/blob/d9957c3fe5cad6a209326be03cb62c761425e4e7/.github/skills/process-study-report/SKILL.md) agent and skill (`neqsim_cli.py process-report`) | Yes, on the two-stage example. 13 of 13 balances passed, 37 of 39 checks passed, 2 warnings (draft basis, unverified standards list), 0 failures |

### Changing a model

Edit the process definition (for example `outletPressure` of `LP valve` from 10 to 5 bara) and run it again. For several values at once, use `runParametricStudy` with one sweep and the outputs you want. A three-point sweep of the LP pressure (3, 5 and 10 bara) gave final liquid of 42,356.5, 43,570.1 and 45,183.5 kg/hr.

Do not rely on `manageSession` for editing a model built from a process definition. In 3.31.0, `modify` failed with "Unit not found" and `run` emptied the session in our test. It is a candidate for an upstream issue.

### Reports

For a report a person will review, use NeqSim's `process-study-report` workflow. It is NeqSim's own, so the plugin does not duplicate it. What we ran, tested on NeqSim 3.31.0 and the pinned NeqSim revision `d9957c3`:

```sh
# one-time, in a scratch folder: fetch only the report tool (about 18 MB)
git init report-tool && cd report-tool
git remote add origin https://github.com/equinor/neqsim
git sparse-checkout init --cone && git sparse-checkout set devtools
GIT_LFS_SKIP_SMUDGE=1 git fetch --depth 1 --filter=blob:none origin d9957c3fe5cad6a209326be03cb62c761425e4e7
GIT_LFS_SKIP_SMUDGE=1 git checkout FETCH_HEAD
pip install python-docx matplotlib pymupdf openpyxl pyyaml neqsim==3.31.0

# run it on your saved process definition
PYTHONPATH=devtools python devtools/neqsim_cli.py process-report process.json --out report --no-word
```

It writes a Word report, a validation report, process and block flow drawings and data tables under `report/`. Edit `report/inputs/basis.yaml` and rerun with `--basis` to confirm the basis. Check the validation report. A clean report does not prove the design is right: **it does not flag a valve that raises pressure** (it only lists the negative pressure drop), so check pressures yourself. A quick table from `runProcess` is a screening result.

### Things seen on a larger process (20 units, NeqSim 3.31.0)

Tested on a well stream, `TwoFluidPipe` flowline, choke, parallel HP separators, stabilizer column, recompressors, parallel compressors, coolers and scrubbers. Use these as practical notes. None is a plugin feature.

- **`runProcess` replies can be truncated.** For this process the reply was 402 KB against a 286 KB limit and the `report` field, which has the equipment results, was omitted while `status` still said `success`. Check `truncation` in the reply. Get numbers from the `process-study-report` data tables (`data/stream_properties.csv`, `data/equipment.csv`) or ask for the full report as the `truncation` block says.
- **Drawings.** `process-report` splits a 20-unit process over 2 to 3 A3 sheets, in black and white. `--max-units-per-sheet` does not give one sheet. `process-overview` needs `--no-supporting-slides` and collapses a process of this size to one block. A one-page overview needs a manual composite until NeqSim supports it.
- **Utilization.** `runProcess` returns `utilizationSnapshot` and `bottleneckRanking`. For separators these use a gas load factor that, in our test, disagreed with the mechanical-design sizing (226% at the sizing point). Say which basis you use. A rate or GOR sweep can be done with `runProcess` over several definitions; we did it with a script that is not part of the plugin and should become a community skill.
- **Moving a design from one case to another.** To keep a design fixed, set the vessel `internalDiameter` and `separatorLength` and the driver ratings from the first case. Compressor surge and stonewall were not checked, because no compressor curves were set.

## Where to keep the process between sessions

This is the part specific to the host.

| Option | Use when | Notes |
| --- | --- | --- |
| **Google Drive connector** | Connected in the host | Save the JSON as a plain file (no conversion). Find it again by title. Tested: a saved case was found, downloaded and rebuilt with identical results. In Claude, upload with a file reference (`sha256:<hash>:<absolute path>`) so the file does not pass through the chat, set `disableConversionToGoogleType`, and compare the SHA-256 of the downloaded copy with the original after download. A downloaded file is untrusted input, so keep it in its own folder. The connector can usually only change files it created |
| **Project files or upload** | Claude Projects, or attaching a file in the next chat | Simplest for one user |
| **Git repository** | The model belongs with project code | Gives history and diffs |
| **Local download** | No connector | The user keeps the file |

Ask the user where to keep the file at the start. Save after every accepted change, and name the file after the process so it can be found. In a later session, load the file and run it again with the same NeqSim version (this release is pinned to 3.31.0).

## Reproducibility and confidentiality

- The definition holds no solved state. Results are regenerated each run, and the same definition on the same NeqSim version reproduces the same numbers.
- A reproducibility check shows that the model re-runs identically. It does not show that the model matches the real fluid or plant.
- The file contains the full fluid composition and operating conditions. Keep it in approved storage and do not make it public.

## Known gaps in NeqSim 3.31.0 (candidates for upstream)

- **No check that a valve lowers pressure.** A valve set to raise pressure from 60 to 80 bara ran with a "passed" quality gate and no warning. Check valve and pump pressures by hand.
- **The report tool has the same blind spot.** The professional report lists the valve's negative pressure drop but still validates as pass with warnings.
- **Mermaid flowsheet.** The generated text adds an empty "Feed" node (`style Feed` names a node that does not exist).
- **`manageSession` from a process definition** cannot be modified (above). The cause is in the source: a session created from a process definition does not keep its equipment list, so the first `run` rebuilds an empty process.
- **Mole-fraction warning.** Components given as percentages produce a warning that mole fractions sum to 100. The warning is correct, because NeqSim normalizes them. Give mole fractions that sum to 1.
- **Utilization basis.** Separator utilization from the gas load factor disagrees with the sizing basis.
- **`runProcess` reply size.** A 20-unit process gives a truncated reply.
- **PFD sheets.** A3 only, black and white, no one-sheet option.

Issues for these (filed in `EvenSol/NeqSim-Colab` because `equinor/neqsim` was not reachable): [#234](https://github.com/EvenSol/NeqSim-Colab/issues/234) valve pressure, [#235](https://github.com/EvenSol/NeqSim-Colab/issues/235) `manageSession`, [#236](https://github.com/EvenSol/NeqSim-Colab/issues/236) Mermaid node, [#238](https://github.com/EvenSol/NeqSim-Colab/issues/238) PFD sheets and colour, [#239](https://github.com/EvenSol/NeqSim-Colab/issues/239) `runProcess` size, [#240](https://github.com/EvenSol/NeqSim-Colab/issues/240) utilization basis. Move them to `equinor/neqsim` when access is available.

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
