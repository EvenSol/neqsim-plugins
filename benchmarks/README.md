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

For 0.1.15, download [the public case](wet-gas-0.1.15.json) as raw bytes.
It uses NeqSim 3.32.0, agent revision `22c0735c` and skills revision
`d3b5a597`. Use the matching extracted skill with the cached runner.

```sh
NEQSIM_OFFLINE=1 python -I -S scripts/replay_water.py --verify wet-gas-0.1.15.json --sha256 6a4c61d52f0ee7be55866ce84ee51ba3b08d97984ce1ceb9987ac754fc38177a
```

This fixed example was captured on 18 December 2026 through local Java MCP.
Its results are identical to the 0.1.14 case on NeqSim 3.31.0. Verify each
attachment with its matching build before comparing results. A digest from
an earlier release cannot override the engine and revision checks.

For 0.1.14 with NeqSim 3.31.0 and agent revision `1d5e2aa1`, download
[the earlier case](wet-gas-0.1.14.json) as raw bytes and run

```sh
NEQSIM_OFFLINE=1 python -I -S scripts/replay_water.py --verify wet-gas-0.1.14.json --sha256 51f3f921f7d80ad8d9f6623f6911d162a28335333a766a29491ddb02c114a664
```

The 0.1.13 and 0.1.14 releases use the same 3.31.0 engine.

For 0.1.13 with community skills revision `aecd55b6`, download
[the public replay](wet-gas-0.1.13.json) as raw bytes.
With the matching session skill and cached Java runner, run

```sh
NEQSIM_OFFLINE=1 python -I -S scripts/replay_water.py --verify wet-gas-0.1.13.json --sha256 5951f53307d2f7e3045a0a63b945868bb150aecde44cd9d6ec130df885e132e1
```

The 0.1.13 example was captured on 13 December 2026 through local Java MCP.
For a [client transfer trial](../docs/client-checks.md#public-case-01-across-installations),
request a fresh capture with the evaluator's trial ID. A fixed example cannot
pass that check.

### Earlier versions

For 0.1.12 with community skills revision `aecd55b6`, use
[the matching replay](wet-gas-0.1.12-aecd55b6.json) and SHA-256
`6619d1976a5bc621b2a86dcf9a357fb933b28241ddcad37fee60da2ea59a3d69`.

For the earlier 0.1.12 build with community skills revision `e1ea4b6b`,
use [its original replay](wet-gas-0.1.12.json) and SHA-256
`880a8f497a60a3897a50ca1e839b42442ec05bd3b2db778f65e0f26619c76818`.
The verifier checks source revisions even when the plugin version matches.

Download [the 0.1.11 study](wet-gas-0.1.11.json) as raw bytes. From the
matching extracted session skill directory, with the pinned runner cached,
run

```sh
NEQSIM_OFFLINE=1 python -I -S scripts/replay_water.py --verify wet-gas-0.1.11.json --sha256 fded1831370057203afa841b7b90b64c78642a6ae902773b1094c00ed71146d2
```

This example came from the locally installed Codex CLI plugin scripts and
Java MCP on 13 December 2026. Compare the recorded agent and feed screen
with `python -I -S scripts/catalog.py --resolve pvt-agent --kind agent --source community`.
The screen checks the input. The phase results come from the Java flash.

The predicted water content in the gas
rises from 686.814 to 919.538 to 1218.708 molar ppm on a wet basis. The
aqueous phase persists at all three temperatures. As the temperature
rises, more water enters the gas at equilibrium. The phase fractions in
the JSON let you check that the total water inventory remains 0.1 mol
per mole of feed. This is a regression example with no experimental
reference. Retain its original pins when testing a later version. See
[the client checks](../docs/client-checks.md#public-case-01-across-installations)
for a fresh capture.

For the [0.1.10 study](wet-gas-0.1.10.json), use the matching session ZIP and
SHA-256 `02dda9bdb811d2b661831bc823a280607af3eb8152ed7266b344a22c3a3ada31`.

For an earlier comparison use the [0.1.9 study](wet-gas-0.1.9.json) with
the [matching 0.1.9 build](https://github.com/equinor/neqsim-plugins/actions/runs/49115115881)
and SHA-256 `45c2a7aecd9f451a7c71395bab475c84bcb68f0501b89722b6a7ad08f3d93d11`.
Each version verifies its own contract. Compare the results after replay.

### Independent check of the aqueous phase

“How much methane dissolves per kilogram of water at 25 °C? Does the
SRK-CPA prediction fall within the reported uncertainty at every measured
pressure?” Run `python tests/benchmark_session.py` after building both ZIPs.
The full-pack launcher uses the same synthetic feed, model and two-phase
checks. Only pressure changes from the 25 °C replay point. No measurement
is interpolated to 40 bara.

The six measurements are the entire 298.15 K isotherm from Böttger,
Kamps and Maurer, *Fluid Phase Equilibria* 407 (2016), 209–216,
[DOI 10.1016/j.fluid.2015.03.041](https://doi.org/10.1016/j.fluid.2015.03.041).
The [NIST/TRC ThermoML record](https://trc.nist.gov/ThermoML/10.1016/j.fluid.2015.03.041.json)
was accessed on 12 December 2026. Dataset 1, rows 9–14 report methane
(component 2) in liquid water (solvent 1) by the synthetic gas solubility
method. The archive lists compiler-evaluated expanded uncertainty of
±0.0043 mol/kg at 95% confidence for each point. The colder isotherm is
outside this lab's range.

| Pressure (bara) | Measured (mol/kg water) | NeqSim 3.32.0 (mol/kg water) |
| ---: | ---: | ---: |
| 32.00 | 0.0424 | 0.042503 |
| 41.11 | 0.0527 | 0.053152 |
| 49.89 | 0.0638 | 0.062854 |
| 65.39 | 0.0812 | 0.078720 |
| 86.75 | 0.0993 | 0.098193 |
| 103.60 | 0.1141 | 0.111831 |

The packaged ThermoML skill converts integer kPa to absolute bar and
scores the predictions. Preserve two decimal places in bara to avoid
binary conversion noise. Divide the aqueous methane mole fraction by
the aqueous water mole fraction times 0.018015 kg/mol, the water molar
mass in the [pinned component table](https://github.com/equinor/neqsim/blob/1c7032b2a4e9c9494b2bd131f116dc0f424300c7/src/main/resources/data/COMP.csv).

Require six converged, warning-free results with zero skips and every
absolute residual within its reported expanded uncertainty. This gate uses
the individual measurements. The scorer's default 2% aggregate label is
informational. The observed mean absolute percentage deviation was 1.46%
and the largest absolute residual was 0.00248 mol/kg at 65.39 bara.
This screens dissolved methane only. The data cannot qualify gas-phase
water, other temperatures, saline fluids or hydrate equilibrium. No
independence from historical parameter fitting is assumed.

### Independent check of water in methane gas

“Can a small average error hide a poor prediction at one pressure?”
Before running the study, predict the direction of the change in water
mole fraction when compressing saturated methane at 283 K. Assume liquid
water remains present. Compare the points at 28.22 and 43.74 bara.

Download and extract `neqsim-gas-water-study.zip` from the CI artifact
and run the commands below from the extracted folder. Leave both ZIPs
in its `dist/` intact. The [standalone instructions](gas-water-study.md)
include a prediction exercise. Alternatively, build the two plugin ZIPs
in a checkout and run the same commands there. The benchmark uses
`tests/FlashReference.java` for its Java-only reference path. Use a new
output path. For offline testing, first cache the pinned Java runner
and set `NEQSIM_OFFLINE=1`.

```sh
python benchmarks/gas_water.py gas-water.json --require-targets
```

Retrieve the saved file on another executor. Supply the original
`artifact_sha256` printed on stderr in place of DIGEST. Use Python 3.12
and a JDK 21 with source-file execution. This command needs no Python
site packages.

```sh
python -I -S benchmarks/gas_water.py --verify gas-water.json --sha256 DIGEST --require-targets
```

The verifier checks the original bytes and pins before resolving the
runner. It executes only the installed benchmark inputs and compares the
entire numerical report, including the worst point and the two accuracy
decisions. Elapsed time must be positive and peak RSS must be a positive
integer byte count or null on platforms without this measurement. These
observations and the direct reference route can differ across machines.
Negative or out-of-tolerance absolute residuals invalidate a report before
execution. A digest detects changes in transit when obtained separately.
It does not authenticate a sender.

The direct check uses the matching wheel via JPype when available.
If the wheel is absent, the JDK executes the reference against the
checksum-verified runner JAR in one separate process. A mismatched wheel,
blocked tool or failed MCP calculation stops the study. No direct check
can replace a failed MCP result.


**Expected outcome for NeqSim 3.32.0** The command writes the report and
exits 2 because the largest error exceeds the comparison target. Without
`--require-targets`, a completed comparison returns 0 and still reports
`meets_both_targets`. A failed flash stops the study. CI tests the numerical
baseline and the accuracy decision separately.

#### Data and method

[Chapoy et al., J. Chem. Eng. Data 50 (2005), 1157–1161, Table 5](https://doi.org/10.1021/je049615s)
provides 22 binary measurements over 277.8–297.9 K and 0.491–4.374 MPa.
Use the experimental column only. Exclude the ethane and n-butane mixture.
Multiply the reported values by 0.0001 for wet gas mole fraction and the
pressures by 10 for bara. The extracted community ThermoML skill converts
pressure and scores these manually transcribed measurements. The script
uses the paper directly, without a ThermoML archive lookup.

The synthetic 90/10 mol% feed provides both gas and aqueous phases at
each measured state. The session runs local Java MCP first. A separate JVM
checks both phase amounts and compositions within 1e-8 and
the relative mismatch of component fugacities within 1e-5, as in the
teaching lab. These numerical checks are separate from physical accuracy.
No interpolation to the lab's 40 bara or extrapolation to 303.15 K is
implied. The comparison covers fluid phases only. No independence from
prior parameter fitting is assumed.

#### Answer and limitations

At 283 K the measured water content falls from 530 to 313 wet molar ppm.
With liquid water present, its equilibrium fugacity constrains the product
of pressure, gas water mole fraction and fugacity coefficient. At 43.74
bara the table gives 3.13 × 0.0001 × 1,000,000 = 313 ppm. SRK-CPA gives
341.53 ppm, or 9.115% high. At 28.22 bara the prediction is 494.75 ppm,
6.65% low. A common multiplicative correction would move one result
further from the measurement.

| Metric over 22 points | NeqSim 3.32.0 | Comparison target |
| --- | ---: | ---: |
| Mean absolute percentage deviation | 2.7494% | ≤ 3.1% |
| Largest absolute percentage deviation | 9.1146% | ≤ 8.6% |

These screening targets use the published mean and the larger of the
two reported maximum deviations for the paper's comparison methods.
They are engineering comparisons. The paper reports water detector
calibration accuracy of ±4%, which does not establish a combined
uncertainty for gas mole fraction. The report leaves that field null.

Four additional flashes combine ±0.02 K and ±1 kPa around 283 K and
43.74 bara using the instrument bounds. Predictions span 341.03–342.03
ppm, far short of explaining the difference. These four states are
excluded from the accuracy score. Check a second experimental source
near this pressure before considering any parameter change.

## 02, 03, 09 — Interface checks

“Show the SRK phase envelope for 85/8/4/2/1 mol% methane, ethane, propane,
n-butane and n-heptane. Transport 100 t/h at 75 bara and 35 °C through a
5 km, 300 mm ID line climbing 30 m. Compare the two supported solvers.”

To isolate case 02, ask “Report the natural gas phase envelope with SRK
for the five-component feed above, including dew and bubble points, the
critical point, cricondenbar and cricondentherm.” From the extracted
`skills/neqsim` directory, run

```sh
python scripts/orchestrate.py --plan "Report the natural gas phase envelope"
python scripts/mcp_stdio.py --describe getPhaseEnvelope
echo '{"components":{"methane":0.85,"ethane":0.08,"propane":0.04,"n-butane":0.02,"n-heptane":0.01},"eos":"SRK"}' | python scripts/local_first.py getPhaseEnvelope
```

Expect the PVT agent, feed check and pinned core envelope skill. Inspect
the model and preserve the review requirement. Requesting `mixingRule`
must stop before dispatch with the 3.32.0 binding. An incomplete feed
must fail even when supplied as a JSON string.

From the repository root, `python benchmarks/flow.py flow.json` saves the
workflow plan, runner hash, model, warnings, startup and envelope call times.
The Linux peak RSS covers the shared runner for all three cases. It excludes
the separate Java comparison and is unavailable on other platforms.
The benchmark compares
the same SRK state sequence with [direct Java](../tests/EnvelopeReference.java)
on the verified runner. It checks branch identity, ordering, feed and three
characteristic points. The 1e-7 K and 1e-7 bara absolute limits allow
roundoff in same-build transport while remaining below displayed precision.
These checks do not qualify the EOS against experiments or establish that
every mixture has two complete branches.

The extracted session runs both dew and bubble branches and verifies positive
finite P and T, temperature conversion and pressure drop. For the two-fluid
case it integrates liquid holdup over 20 equal cells and compares against
reported inventory. Keep solver-specific thermal defaults visible. The two
results are separate examples, not a controlled method accuracy comparison.

“Separately calculate the hydrate margin for 90/10 mol% methane and water
at 75 bara and 35 °C.” The sign here is operating temperature minus equilibrium
temperature. This SRK check uses a different feed from the pipeline.

### 03 — Compare two explicit CPA feeds

“Screen the hydrate margin along a synthetic wet-gas line. Use a 9:1
methane to water molar ratio. Compare no inhibitor with MEG at 1 mol% of
the total feed. Use CPA for both and identify the minimum margin.”

Run `python benchmarks/flow.py flow.json` with a new output name. The
saved study includes the specialist plan, both requests, raw tool data,
runner digest, timing and [direct Java check](../tests/HydrateReference.java).
To exercise a single point from the extracted skill directory, run

```sh
python scripts/orchestrate.py --plan "Screen hydrate margins with MEG"
python scripts/mcp_stdio.py --describe runFlowAssurance
echo '{"flowAssuranceJson":{"analysis":"hydrateRiskMap","model":"CPA","components":{"methane":0.891,"water":0.099,"MEG":0.01},"pressure_bara":75,"temperature_C":10}}' | python scripts/local_first.py runFlowAssurance
```

| Distance (km) | Pressure (bara) | Operating (°C) | Margin without MEG (K) | Margin with MEG (K) |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 75 | 10 | −0.206 | 7.947 |
| 2.5 | 60 | 8 | −0.146 | 7.946 |
| 5 | 45 | 7 | 1.591 | 9.617 |

For a negative handoff trial, remove the middle station from a copy of
the reply and adjust the count and summary for the two remaining rows.
Keep the original three-point request. Run `python tests/test_hydrate.py`
to exercise this case through both response checkers. The client must
flag failure even if the server gate passed. It also checks the order,
distance, pressure and operating temperature of every station, the
signed difference to 1e-7 K, minimum margin, count of critical stations
and worst reported risk. This checks the returned labels for consistency.
NeqSim owns the risk thresholds. Keep the original input and review flag.
The 3.32.0 response includes the normalized feed, resolved model and
mixing rule. Both client paths reconcile them with the original molar
amounts and provenance. The feed comparison allows 1e-12 relative error
for floating-point summation with no absolute cutoff for trace species.

These are synthetic stations with excess water, independent of the
hydraulic example. Compare 0.90 methane and 0.10 water with the feed in
the command. The 3.32.0 mapper calls operating minus equilibrium
temperature `subcooling_C`. Check the sign and every station before finding
the minimum. The inhibited minimum shifts to 2.5 km in this calculation.
The difference between the first two inhibited margins is only about
0.002 K, too small to establish a controlling location in a real line.

The 3.32.0 [runner](https://github.com/equinor/neqsim/blob/1c7032b2a4e9c9494b2bd131f116dc0f424300c7/src/main/java/neqsim/mcp/runners/FlowAssuranceRunner.java)
rejects a nonempty `analysisConfig`, an unknown field and an unfamiliar
model name for this analysis. In 3.31.0 it ignored the config and used SRK
for an unfamiliar name. The client rejects the same inputs before execution. The 1e-7 K comparison tolerance covers roundoff
in the same CPA build. It does not represent experimental uncertainty.
These tests do not validate inhibitor dosage, hydrate kinetics or the
stable solid phase at subzero temperatures. The experimental screen below uses different, nominal aqueous compositions.

#### Transfer and replay a hydrate map

Ask “Save the inhibited three-station CPA profile so a second installation
can reproduce it. Give me the receipt separately.” Save the following
synthetic tool arguments as `request.json` in a writable study directory.
Use the same file on both installations. Even whitespace changes its hash.

```json
{
  "flowAssuranceJson": {
    "analysis": "hydrateRiskMap",
    "model": "CPA",
    "components": {"methane": 0.891, "water": 0.099, "MEG": 0.01},
    "profilePoints": [
      {"km": 0, "pressure_bara": 75, "temperature_C": 10},
      {"km": 2.5, "pressure_bara": 60, "temperature_C": 8},
      {"km": 5, "pressure_bara": 45, "temperature_C": 7}
    ]
  }
}
```

Use the trusted script from each extracted `skills/neqsim` directory.
Choose a new output file on a filesystem supporting hard links. On the
sender run

```sh
python -I -S scripts/hydrate_transfer.py --request request.json --capture map.json
```

The result contains the MCP payload and client-recorded identity, including
the input hash, package version, source pins and pinned runner digest.
Handle the map and request as study data. On the receiver use the original
request and replace DIGEST with the sender's separate `artifact_sha256`.
Do not regenerate it from the received file.

```sh
python -I -S scripts/hydrate_transfer.py --request request.json --check map.json --sha256 DIGEST
python -I -S scripts/hydrate_transfer.py --request request.json --replay map.json --sha256 DIGEST
```

The first command returns `transfer_checked` without Java. It checks the
file and original input but cannot authenticate the sender. Only use the
second when explicitly repeating a completed calculation. It verifies the
transfer before starting the pinned local runner, sends only the separately
supplied original request and compares the full result including warnings
and review flags. Expect `replayed` for three stations. Object key order and
provenance clocks may vary. Small numerical changes can fail the exact
comparison and require review.

For a negative test, change the input to the untreated feed while keeping
the same stations. The original map must fail before Java starts. The
extracted-package test also simulates a sender that mislabeled a real
untreated result with the inhibited request hash and recalculated the
file digest. Both commands reject the untreated feed before Java starts.
If the sender also replaces the feed metadata with the expected values,
the offline check can pass. A fresh replay still detects the inconsistent
equilibrium temperatures. This comparison cannot establish physical accuracy.

#### Distinguish two clients running the same hydrate request

For example, give two installations the identical three-station request
above. The evaluator runs the first command separately for each installation
and keeps the two receipts outside the result files. Replace ID and
REQUEST_DIGEST with the corresponding `trial` and `request_sha256`.
Use a fresh result filename on each sender. Replace RESULT_DIGEST with
that sender's separate `artifact_sha256` for the last two commands.

```sh
python -I -S scripts/hydrate_transfer.py --request request.json --new-trial
python -I -S scripts/hydrate_transfer.py --request request.json --capture map.json --trial ID --request-sha256 REQUEST_DIGEST
python -I -S scripts/hydrate_transfer.py --request request.json --check map.json --trial ID --request-sha256 REQUEST_DIGEST --sha256 RESULT_DIGEST
python -I -S scripts/hydrate_transfer.py --request request.json --replay map.json --trial ID --request-sha256 REQUEST_DIGEST --sha256 RESULT_DIGEST
```

The evaluator can issue the trial and check the result without Java.
Try the first attachment and its genuine digest with the second trial ID.
Both receiver commands must stop before Java starts. A changed request,
even a whitespace edit, must also stop before capture. No trial metadata
is sent to the solver. Capture and replay each perform one local calculation.
The receipt's `elapsed_s` measures the local transfer operation, including
runner startup when applicable. It excludes chat and file delivery time.

#### Experimental comparison

For a separate local comparison, transcribe the DW, MEG10 and MEG20
columns of [Semenov et al.,
Data in Brief (2023), Table 1](https://doi.org/10.1016/j.dib.2023.108892).
Save `observations.csv` with header `MEG_mass_pct,pressure_MPa,temperature_K`.
Use 0, 10 or 20 in the first column. Enter the five pressure and temperature
pairs per series in published order, with pressure **before** temperature.
The [reader](hydrate_data.py) checks a digest of the numeric transcription
before starting Java. The article table is not bundled. Keep the input and
generated study in approved storage.

```sh
python benchmarks/flow.py measured.json --hydrate-data observations.csv
```

The `hydrate_measurements` record uses all 15 observations
(4.77–8.84 MPa). These series stay above 273.15 K. The aqueous MEG levels
are nominal mass percentages before adding gas. For each mole of water
use `(w / (1-w)) × 18.01528 / 62.068` moles of MEG, where w is the aqueous
mass fraction. Use 9 mol methane and repeat with 1 mol as a loading
sensitivity. Neither loading reconstructs the experimental cell inventory.

For each observation solve at measured pressure and at ±0.02 MPa. Check
whether the predicted temperature range overlaps the measured temperature
±0.1 K. Both instrument uncertainties have coverage factor 2. This is an
interval check, not a combined confidence interval. Report all signed
errors (calculated minus measured) even when there is no overlap. CI tests the comparison with synthetic data. Passing CI does not imply agreement.
Exact solution composition, gas loading, other sources of uncertainty
and independence from model fitting still need review.

#### Separate the water reference error from the MEG effect

Why is the inhibited equilibrium temperature too low? Predict the direction
of the error in the MEG effect before checking the result. The DW and
inhibited observations have different pressures. Subtracting temperatures
by row number would include the effect of that pressure difference.

For a paired screen, append `suppression_K` to the CSV header and the
corresponding published ΔTₕ in kelvin to **every** row, including the
zeros for DW. Keep the same 15 rows and order. The four-column file
has its own numeric checksum. An altered value or an incomplete series
stops the study before the runner starts.

```sh
python benchmarks/flow.py paired.json --hydrate-data paired.csv
```

For each inhibited state, the client requests another CPA map at the
same pressures and methane loading with only MEG removed. The two loadings
and three pressures per observation give 60 additional calculated states.
The number of experimental observations stays at 15. In each inhibited
row of `hydrate_measurements.primary`, inspect `suppression`.

- Predicted suppression is the water-only hydrate temperature minus
  the inhibited temperature. Positive `signed_error_K` inside `suppression`
  means the model overpredicts the published suppression.
- The implied water reference is the measured inhibited temperature plus
  the published suppression. It is a derived comparison value. Its error
  and the suppression error share data. Subtract the latter from the
  former to recover the original signed inhibited-temperature error.
- `pressure_endpoints_K` contains differences at the lower and upper
  pressure, in that order. These use common pressure perturbations and
  do not quantify uncertainty in the reported suppression.

On 3.32.0 at 9 mol methane per mole water, mean signed differences were

| Nominal aqueous MEG | Implied water reference (K) | Suppression (K) | Inhibited temperature (K) |
|---|---:|---:|---:|
| 10 mass% | −0.1815 | +0.3154 | −0.4969 |
| 20 mass% | −0.1823 | +0.3636 | −0.5460 |

At 1 mol methane per mole water the mean suppression errors were +0.3113
and +0.3564 K. Across both series the largest change in predicted
suppression from changing gas loading was 0.0074 K or less. For the
common pressure perturbations it was below 0.0007 K. This decomposition
describes the discrepancy at nominal concentrations. It cannot isolate
the cause or support an injection rate. Verify the actual solution
compositions and test independent data before considering a model change.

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

Use Java 21 with the compiler module and the installed 3.32.0 wheel. Obtain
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

## PVT package trial — synthetic oil report and E300 replay

Use the matching session and full public ZIPs in `dist/`. The synthetic
case uses the packed community assay review and NeqSim's 3.32.0 Pedersen
toolkit through local JPype. The pinned MCP server's `characterizeFluid`
tool does not produce this report package. Use Python 3.12, Java 21, the pinned
NeqSim wheel, PyYAML, NumPy, SciPy, Matplotlib, Pillow, python-docx and
ReportLab in a prepared environment. Choose a new local output directory.

```sh
python benchmarks/pvt_package.py oil-study
python benchmarks/pvt_package.py --verify oil-study
```

The first command runs the packaged synthetic example under strict
acceptance checks. It audits the split, calibrates against constant
composition expansion data, checks five synthetic holdout metrics and
reimports the exported fluid in a fresh process. Read the warnings in
the receipt. The second command checks the local manifest, report files
and numerical evidence without loading serialized models or rerunning
calculations. It checks the six errors against the original observations
and limits, reconciles the report snapshot with the final dataset and
compares the E300 audit with the separate replay record.

For a transfer, keep the original `manifest_sha256` outside the study
directory. On the receiving machine, set `DIGEST` to that trusted value
and use the verifier from your own checkout.

```sh
python -I -S benchmarks/pvt_package.py --verify --sha256 "$DIGEST" oil-study
```

Require `transfer_checked: true` for this step. Without the digest the
check covers local consistency only. Matching bytes do not establish
authorship, visual quality, experimental accuracy or simulator compatibility.
Review local paths in the generated reports before sharing.

The assumed clean disposition is limited to the bundled synthetic fixture.
It cannot be applied to a real bottle. No laboratory measurement or external
reservoir simulator is involved. Run `python tests/test_pvt_handoff.py`
for the separate blocked-sample and unsupported-method checks.
