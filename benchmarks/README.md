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
