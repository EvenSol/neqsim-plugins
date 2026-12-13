# OPM Flow and NeqSim handoff

## Separate reservoir execution from surface replay

Check whether the approved execution environment contains a working Flow
simulator. Installing a deck parser alone cannot run the simulation. If
Flow is unavailable, use the project's workstation or approved container.
Retain the deck and all includes together, simulator version, command,
unit system, datum, standard conditions, schedule revision, run log and
completion status. Check convergence and material balance before export.
Treat decks, fluid files, schedules, summaries and well coordinates as
project data under the [study handoff](study-handoff.md).

Use the project's summary reader to export one aligned field observation
per year. Confirm the deck units and convert to this exact CSV header.

```csv
year,FOPR_Sm3_d,FWPR_Sm3_d,FGPR_Sm3_d,FPR_bara
2030,7500,2500,900000,210
2031,6100,3900,810000,186
```

Keep gas and liquid reference conditions with the CSV. Return the run ID,
deck and CSV hashes, sampling convention and well allocations. FPR is
average reservoir pressure. A well model must supply the flowing wellhead
pressure. Water cut is FWPR divided by FOPR plus FWPR, undefined for zero
liquid. Never infer phase volumes from gas-equivalent stream Sm3/day.

Use a revision of the community reservoir-surface coupling workflow with
the summary module. Check the pinned source before import. If missing,
report that dependency and retain the validated CSV for later replay.

```python
from pathlib import Path
from reservoir_surface_coupling.summary import read_summary, replay_summary

profile = read_summary(Path("annual.csv"), run_id="case-07")
# solve_year is the project's configured NeqSim surface adapter.
result = replay_summary(Path("annual.csv"), "case-07", solve_year)
```

Inspect failed years and the minimum local hydrate and wax margins.
Reconcile surface constraints with another Flow run before claiming
coupled convergence. Never substitute an E300 composition for a validated
black-oil PVT deck. Reject nonfinite properties or VFP points, check
stock-tank densities and pressure ordering, and verify the simulator
accepts every include before starting the forecast.

## Network discovery and long calculations

On servers advertising network support, request
`getSchema("well_network","input")` and
`getExample("well-network","two-wells")` before sending the example
as processJson to runProcess. Other examples are tieback and loop.
Verify convergence, residual, mass balance, signed source rates,
velocity basis, temperature settings and fallback warnings. An isothermal
result cannot establish heat loss. Distinguish an unset hydrate threshold
from an unreachable one. Zero hours means already at or below the target.

If the server lacks this route or the calculation times out, use an
approved local worker as in the long-study instructions. Save this as
study.py in a fresh run directory with network.json and a compatible
NeqSim installation. Retain stdout, stderr and the network file hash.

```python
import json
from pathlib import Path
from neqsim import jneqsim

request = Path("network.json").read_text(encoding="utf-8")
solver = jneqsim.process.equipment.network.WellNetworkJsonSolver
response = json.loads(str(solver.solve(request)))
temp = Path("network-result.tmp")
temp.write_text(json.dumps(response, allow_nan=False), encoding="utf-8")
temp.replace("network-result.json")
if response.get("status") != "success" or response.get("converged") is not True:
    raise SystemExit("Review network-result.json before continuing")
```

Launch with the prepared interpreter and no arguments. Use the host job
monitor for progress or cancellation. A timeout or partial file gives no
evidence of infeasibility. Keep the failed case and the last diagnostics.

## Local Flow execution on an approved host

Use only an operator-selected trusted Flow executable and a reviewed project
deck including its dependencies. Never take executable paths from model output.
The plugin does not install Flow. Check the installed server's runReservoir
schema for exportReservoirCoupling before requesting METRIC PVT and VFP
includes. Qualify the surface stock basis and pressure range separately.
Insert the includes in a complete deck before running the simulator.

```sh
python scripts/run_flow.py --flow "$FLOW_BINARY" --deck "$CASE_DATA" --output run-07 --timeout 3600
```

Use a fresh output directory. The manifest hashes the main deck only.
Archive includes with their own hashes. Inspect flow.log and simulator
reports for final date, convergence and balance even after a zero exit.
Do not replay partial runs as complete. Export annual.csv as above.
If the community package provides forecast_request and the installed
server advertises productionForecast, use forecast_request with the
reviewed PI, tubing and tieback model. Pass only its request field to
runReservoir. Preserve the source field and inspect each year separately.
