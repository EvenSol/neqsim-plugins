# Working with process models

How to build a process model with the NeqSim plugin, simulate it, save it, and pick it up again in a later session, with a process report that shows the flowsheet and stream summary together.

A worked example is in [`examples/process-persistence`](../examples/process-persistence). It is a two-stage separation: an HP separator, a valve to LP pressure and an LP separator.

## The idea

A cloud or CI session is temporary. Whatever is not saved outside it is lost when the session ends. The plugin therefore keeps a process in a small text file and rebuilds the model from it each time.

| Piece | What it is | Kept where |
| --- | --- | --- |
| **Case file** (`case.json`) | The definition: feed, composition, thermodynamic model, equipment and specifications. No solved results. | You keep it (Drive, project files, repository) |
| **Solved process** | Built from the case file and run in the session with NeqSim. | Session only, rebuilt on demand |
| **Process report** (`report.json`, `report.html`) | Flowsheet, stream table, status, balances, what changed, run history. | Optional, saved next to the case file |

You do not need a database server. A database only pays off when a team needs shared search, access control and audit across many runs.

## Case file

```json
{
  "name": "two-stage-separation",
  "model": "SRK",
  "feed": {
    "temperature_C": 50.0,
    "pressure_bara": 60.0,
    "flow_kg_hr": 100000.0,
    "composition_mol": {"methane": 70.0, "ethane": 8.0, "propane": 5.0, "nC10": 7.5}
  },
  "units": [
    {"type": "separator", "name": "HP separator"},
    {"type": "valve", "name": "LP valve", "outlet_pressure_bara": 10.0},
    {"type": "separator", "name": "LP separator"}
  ]
}
```

- Temperatures are in °C, pressures in absolute bara, mass flow in kg/hr, compositions in mol%.
- `units` is a chain. Each unit takes the liquid from the one before. A separator also gives a gas product.
- Supported unit types today: `separator` and `valve`. Anything else fails with a clear error. Larger flowsheets (mixers, compressors, recycles) need the NeqSim process API directly, from Python through JPype or from Java.
- Unit names must be unique. Changes are reported by unit name, so keep names stable.

## Step by step

Use the virtual environment from the README, with `neqsim==3.31.0` installed.

1. **Build and solve.** Ask Claude to build the model, or write `case.json` yourself.

   ```bash
   python examples/process-persistence/run_process.py run case.json results.json
   ```

   Check the printed mass balance error and warnings. Do not treat a run as good until you have.

2. **Make the report.**

   ```bash
   python examples/process-persistence/make_report.py case.json OUT --note "Initial case"
   ```

   This writes `OUT/report.json` and a self-contained `OUT/report.html`.

3. **Save the case.** Keep `case.json` somewhere that outlives the session. See [Where to save](#where-to-save).

4. **Change the process and re-solve.** Use `update_process.py`, which applies the change, solves, checks, writes the report and keeps the history in one step. See [Changing a model](#changing-a-model).

   ```bash
   python examples/process-persistence/update_process.py update OUT OUT2 --set "LP valve.outlet_pressure_bara=5"
   ```

5. **Resume in a later session.** Give Claude the saved case file, or the whole output folder (it holds `case.json`, `report.json` and `report.html`). It rebuilds the model on the pinned NeqSim version and re-solves. To confirm a reload reproduces earlier results:

   ```bash
   python examples/process-persistence/run_process.py compare results_old.json results_new.json
   ```

## The process report

The report is a single page with:

- **Status banner.** Run number, time, model, NeqSim version, and chips for solver status, mass balance, energy balance and warnings. The pill says whether the run solved and the checks passed.
- **Flowsheet.** Drawn from the case file, so the picture cannot drift from the model. It stays at the top while you scroll. Hovering a stream, or its table column header, highlights the other.
- **Stream summary.** One column per stream: temperature, pressure, mass flow, vapour fraction and composition.
- **What changed.** After a change, the exact input difference (for example `units[LP valve].outlet_pressure_bara: 10.0 → 5.0`). Stream values that moved are highlighted with an arrow and the earlier value.
- **Equipment and run history.** Pressure drop and temperature change per unit, and a list of earlier runs with their notes and key results.

The report also checks that the specifications are physically sensible. For example, a valve set to raise pressure is flagged as a warning and the status becomes "check", even though the solver itself accepts it. These checks are limited to what the script tests today, so a clean report is not proof of a good design.

The page is a snapshot. The header shows when it was generated, so an out-of-date report is easy to spot. A failed or non-converged solve is shown in the banner and warnings. It is not hidden.

### Showing the report

- **As an artifact (Claude cloud).** Claude publishes `report.html` as a private artifact. After a change, it republishes to the same artifact, so the link stays the same and shows the latest run. Some organizations block the artifact host, in which case the page will not open.
- **As a file.** `report.html` is self-contained. Download it and open it in a local browser. Only the Google Fonts stylesheet is loaded from outside, and the page falls back to system fonts if that is blocked. Use this route where artifacts are blocked.
- **In the chat reply.** The stream table can always be given as a text table in the reply.

## Changing a model

`update_process.py` is the one command for changes. `BASE` can be a `case.json`, a `report.json`, or an output folder. The new output folder is self-contained and is the next `BASE`.

```bash
# change one or more values
python update_process.py update OUT OUT2 --set "LP valve.outlet_pressure_bara=5" --set "feed.pressure_bara=55"

# add or remove equipment with a patch file
python update_process.py update OUT2 OUT3 --patch patch.json

# undo: restore an earlier run as a new run
python update_process.py update OUT OUT4 --prev OUT3 --note "restore run 1"
```

Targets are `feed.<field>`, `model` or `<unit name>.<field>`. A new component can be added under `feed.composition_mol`. A patch file looks like this:

```json
{
  "set": {"LP valve.outlet_pressure_bara": 5},
  "add_unit": [{"type": "valve", "name": "Mid valve", "outlet_pressure_bara": 30, "after": "HP separator"}],
  "remove_unit": ["LP separator"]
}
```

Mistakes give a short error that names the valid choices (unknown unit, unknown field, unsupported unit type, a model other than SRK). Nothing is solved or written in that case. Every change appears in the report's "Changed since" banner and the run history, and an undo is a new run, so the history is never rewritten.

## What-if sweeps

Vary one input over a list of values and get a table plus one small chart per output:

```bash
python update_process.py sweep OUT SWEEP --vary "LP valve.outlet_pressure_bara=3,5,8,10,15,25"
```

This prints a table for the chat reply and writes `sweep.html`, `sweep.csv` and `sweep.json`. A case with a problem, such as a valve that would raise pressure, is flagged in red and not hidden. Sweeps use the same checks as the report, so a flagged row should not be used for conclusions.

## Where to save

| Option | Use when | Notes |
| --- | --- | --- |
| **Attach to a Claude Project, or upload in the next chat** | Simple personal use | The file goes into the next conversation, and Claude rebuilds the model. |
| **Google Drive connector** | The Drive connector is on | Claude writes the case as a plain JSON file and finds it again by title. The connector can usually only change files it created itself. |
| **Git repository** | The case belongs with project code | Commit the case file and report. Git gives history and diffs. |
| **Local download** | No connector | The user keeps the file. |

The Drive route was tested: a case saved to Drive was found by search, downloaded, rebuilt and reproduced the earlier results exactly.

### The optional run log

`engineering_history.py` in the plugin skill folder keeps a SQLite log of studies, runs, validation checks and decisions. It is local and has no server. Use it when you want a searchable history, and export it to approved storage, because the session's own copy is lost with the session. Use `public` or `private` as the classification.

## Reproducibility

- The case file has no solved state. Results are regenerated each run.
- Pin the NeqSim version. The report records it. A saved case rebuilt on the same version reproduces the same numbers. Another version may differ.
- The optional native `.neqsim` file (a saved solved process) loads and re-runs on the same version, but it is large and tied to that version. Prefer the case file.
- A reproducibility check shows that a model re-runs identically. It does not show that the model matches the real fluid or plant. Validate against measured data before design use.

## Confidentiality

A case file and report contain the full fluid composition and operating conditions. Store them in approved project storage. The report states the case checksum, which detects accidental change but does not authenticate the file. Do not publish private cases as shared artifacts.

## Limits

- Only separator and valve chains are supported by the case file today, and only the SRK model.
- A sweep varies one input at a time.
- The flowsheet layout is a simple left-to-right chain. Recycles and branches need new drawing code.
- The report is generated by a script run in the session. Updating a published artifact is a separate step each time.
- Python packages are not kept between cloud sessions, so a later session installs `neqsim==3.31.0` again.
