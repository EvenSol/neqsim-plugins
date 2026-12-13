# Working with process models

How to build a process model with NeqSim in a Claude, ChatGPT or Copilot session, change it, and pick it up again in a later session.

The simulation, sweeps, model versions and professional reports all come from NeqSim and its community agents and skills. This plugin adds only what is specific to the hosts: where a process is kept between sessions, and what to do when a host cannot show a page. A worked example is in [`examples/process-persistence`](../examples/process-persistence).

## The idea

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

Give component amounts as mole fractions that sum to 1. NeqSim normalizes other totals but warns. The full example is [`two-stage-separation.json`](../examples/process-persistence/two-stage-separation.json). NeqSim supports many more equipment types, recycles, columns and several equations of state. Use `getExample` in the MCP server for templates, and the [`process-model`](https://github.com/equinor/neqsim/blob/d9957c3fe5cad6a209326be03cb62c761425e4e7/.github/agents/process-model.agent.md) agent and [`neqsim-process-modeling`](https://github.com/equinor/neqsim/blob/d9957c3fe5cad6a209326be03cb62c761425e4e7/.github/skills/neqsim-process-modeling/SKILL.md) skill for building a model from plant or PVT data.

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
| Flowsheet picture and tables | `generateVisualization`, `generateReport` | No |
| **Professional process report** | [`process-study-report`](https://github.com/equinor/neqsim/blob/d9957c3fe5cad6a209326be03cb62c761425e4e7/.github/skills/process-study-report/SKILL.md) agent and skill (`neqsim process-report`) | No. Its tooling is in the NeqSim repository's `devtools` and has its own Python requirements |

### Changing a model

Edit the process definition (for example `outletPressure` of `LP valve` from 10 to 5 bara) and run it again. For several values at once, use `runParametricStudy` with one sweep and the outputs you want. A three-point sweep of the LP pressure (3, 5 and 10 bara) gave final liquid of 42,356.5, 43,570.1 and 45,183.5 kg/hr.

Do not rely on `manageSession` for editing a model built from a process definition. In 3.31.0, `modify` failed with "Unit not found" and `run` emptied the session in our test. It is a candidate for an upstream issue.

### Reports

For a report a person will review (basis, stream and composition tables, balances, block and process flow diagrams, validation), hand the solved model to the `process-study-report` agent. It is NeqSim's own report workflow, so the plugin does not duplicate it. Treat a quick table from `runProcess` as a screening result, and note that it has not been checked against measured data.

## Where to keep the process between sessions

This is the part specific to the host.

| Option | Use when | Notes |
| --- | --- | --- |
| **Google Drive connector** | Connected in the host | Save the JSON as a plain file (no conversion). Find it again by title. Tested: a saved case was found, downloaded and rebuilt with identical results. The connector can usually only change files it created |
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
- **`manageSession` from a process definition** cannot be modified (above).
- **Mole-fraction warning.** Components given as percentages produce a warning that mole fractions sum to 100.
