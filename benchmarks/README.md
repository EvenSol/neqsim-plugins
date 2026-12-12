# Engineering replays

These public screening problems extend [roadmap 5823](https://github.com/equinor/neqsim/issues/5823).
Use a normal Python interpreter with assertions enabled and the same NeqSim,
MCP and Java dependencies as the public build. From the repository root run

```sh
python benchmarks/flow.py flow.json
python benchmarks/transient.py transient.json
python benchmarks/separation.py separation-results
python benchmarks/co2.py co2.json
```

Choose new output names. CI runs these cases without writing report files.
Check these prompts against the generated records when testing a client.

## 01 and 16 — Retrieve and reproduce a wet-gas study

“Flash 90 mol% methane and 10 mol% water with SRK-CPA at 40 bara and
20, 25 and 30 °C. Check both phase compositions and component balances.
Return the replay file and give its SHA-256 separately.”

Download [the 0.1.9 study](wet-gas-0.1.9.json) as raw bytes. Use the
matching session ZIP from the same commit. From its extracted skill
directory, with the pinned runner cached, run

```sh
NEQSIM_OFFLINE=1 python -I -S scripts/replay_water.py --verify wet-gas-0.1.9.json --sha256 45c2a7aecd9f451a7c71395bab475c84bcb68f0501b89722b6a7ad08f3d93d11
```

This fixed example came from a local Java MCP run through the Codex CLI
installation on 12 December 2026. The predicted water content in the gas
rises from 686.814 to 919.538 to 1218.708 molar ppm on a wet basis. The
aqueous phase persists at all three temperatures. As the temperature
rises, more water enters the gas at equilibrium. The phase fractions in
the JSON let you check that the total water inventory remains 0.1 mol
per mole of feed. This is a regression example with no experimental
reference. Retain its original pins when testing a later version. See
[the client checks](../docs/client-checks.md#public-case-01-across-installations)
for a fresh capture.

## 02, 03, 09 — Interface checks

“Show the SRK phase envelope for 85/8/4/2/1 mol% methane, ethane, propane,
n-butane and n-heptane. Transport 100 t/h at 75 bara and 35 °C through a
5 km, 300 mm ID line climbing 30 m. Compare the two supported solvers.”

The extracted session runs both dew and bubble branches and verifies positive
finite P and T, temperature conversion and pressure drop. For the two-fluid
case it integrates liquid holdup over 20 equal cells and compares against
reported inventory. Keep solver-specific thermal defaults visible. The two
results are separate examples, not a controlled method accuracy comparison.

“Separately calculate the hydrate margin for 90/10 mol% methane and water
at 75 bara and 35 °C.” The sign here is operating temperature minus equilibrium
temperature. This is a different feed from the pipeline. Inhibitor sensitivity,
kinetics and experimental validation remain open.

## 10 — Transient check

“Raise inlet flow by 5% and check the mass balance over five seconds.”
The steady MCP response has zero elapsed time. The direct API runs ten
0.5 s intervals with 21 physical face elevations. Confirm that the solver
accepted each interval and actually applied the new mass flow. Compare
inventory change with integrated boundary fluxes and sources to 1e-7 kg
per interval. This checks conservation and time advancement, not wave
speed, severe slugging or long-term inventory drift.

## 04, 12, 15 — Separation, constrained screening and study output

“Maximize liquid recovery at MP pressures of 8, 12 or 16 bara subject to
750 kW total shaft power and 1,000 kg/h condensate return.” The SRK case
uses a synthetic dry fluid. Run LP gas through the first booster, combine
it with MP gas, cool the mixture and return knockout liquid to MP. Boost
the remaining gas to HP. Check the fixed point using component rates
relative to feed molar rate and absolute enthalpy flow. A one-iteration
negative control must fail. Reject overall residuals above 1e-3 kg/h,
1e-6 mol/s per component or 1e-3 kW. Review the JSON alongside the Markdown
table and flow sketch. The sketch is not a design PFD. No global optimum,
equipment ratings or product quality qualification is implied.

## 08 — Low-carbon energy

“Compare 30 and 40 °C interstage cooling for 36 t/h pure CO₂ entering
at 5 bara and 40 °C.” Use PR, 18 and 60 bara discharges, 78% isentropic
efficiency, a 50 °C final cooler and a 1 km isothermal 200 mm gas pipeline.
Check single-phase cooled gas, compressor train energy and pipeline mass
closure. The pipeline heat exchange is outside the compressor train boundary.
Impurities, liquid formation and dense-phase transport require other cases.

All tolerances are fixture-specific numerical regression gates. For example,
the 1e-3 kg/h train tolerance is 1e-8 of the feed, and the transient mass
threshold is below 1e-8 of each inlet increment. They are not measurement
uncertainties. Keep independent validation and comparison with live client
outputs separate from these tests.

## Optional release check against upstream scientific contracts

Use Java 21 with the compiler module and the installed 3.31.0 wheel. Obtain
[JUnit Platform Console Standalone 1.11.4](https://repo.maven.apache.org/maven2/org/junit/platform/junit-platform-console-standalone/1.11.4/junit-platform-console-standalone-1.11.4.jar).
The script checks the JUnit SHA-256 before execution. Supply the NeqSim core
checkout from the public build and the local JUnit JAR as positional arguments.

```sh
python benchmarks/core_contracts.py ../neqsim-public-sources/neqsim junit-platform-console-standalone-1.11.4.jar
```

The runner reads test classes and fixtures from the locked Git commit, compiles
only those tests and uses the installed wheel JAR as the implementation. It
leaves the core checkout untouched. JUnit XML stays in a temporary directory.
The summary records the engine digest, core revision and count per class.
Run separately from the fast plugin build. Treat a changed test inventory or
tolerance as a review point before updating pins.

| Roadmap case | Additional evidence from the engine | Remaining integration work |
| --- | --- | --- |
| 03 | Published methane and ternary hydrate fixtures, ice branch and inhibited cases | Measured margin for project-specific feeds |
| 05 | TEG equilibrium contact, stripping recycle and regeneration balances | One fully coupled absorber/regenerator loop exposed through a client |
| 06 | Recycle calculator and dynamic surge controller tests | Qualified compressor maps and physical plant response |
| 07 | LNG cycle builders, SMR and C3MR runs and propane-stage energy balances | Client-driven refrigeration study |
| 11 | Field well network integration and subsea route selection | Unified reservoir-to-topsides case with one material balance |
| 13 | Reactive carbonate pH and closure versus frozen IPhreeqc states | Wider salinity and composition validation |
| 14 | Sizing, cost correlations and equipment list exports | Study-specific vendor calibration |
| 17 | OPM-compatible VFP fixtures, axis order and unit conversions | Live external solver round trip |

Passing these engine contracts establishes no live AI client coverage. A
reference correlation, a synthetic control benchmark and an experimental
measurement answer different questions. Inspect the pinned test sources for
provenance and scope before drawing conclusions.
