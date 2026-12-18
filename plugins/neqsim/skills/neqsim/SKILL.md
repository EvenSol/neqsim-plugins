---
name: neqsim
description: Run NeqSim thermodynamic and process calculations in the current session and find the appropriate core or community NeqSim agent or skill. Use for phase equilibrium, PVT, fluid properties, process flowsheets and NeqSim engineering workflows.
---

# Run NeqSim in the session

Start the official Java MCP server **inside the current Claude, ChatGPT, Codex or Copilot execution environment first**, even when a hosted connector is visible. Reuse the session-local stdio server. If the requested operation needs the full API or startup is unavailable, prefer local Python/JPype or Java with the exact same case, respecting host policy. Never forward inputs automatically. Only use a hosted connector when explicitly authorized for the data and endpoint. If no route is available, return unexecuted instructions. Do not bypass policy denials, retry failed calculations as successes or disclose credentials. With Java 21 and Python 3.12 available, use the following commands from the skill directory. When the Python MCP SDK is absent, the local router uses the bundled standard-library client. Install `mcp==1.29.0` in a session virtual environment for the asynchronous SDK and multi-call studies.

```sh
python scripts/mcp_stdio.py --list
python scripts/mcp_stdio.py --describe runFlash
python scripts/local_first.py runFlash < references/methane-water.json
python scripts/mcp_stdio.py --batch runFlash < cases.json
```

For a sweep or several cases of one tool, put the argument objects in one JSON array and use `--batch`. It starts Java once, sends each case once and prints one response per line in input order. The scripts locate their own directory, so they also run where the host sets `PYTHONSAFEPATH=1`. The SDK route is used only with the tested `mcp` 1.x. With no SDK or another major version preinstalled, the router uses the bundled client. `--doctor` reports `python_mcp_sdk_supported`.

For `runFlash`, send numeric mole fractions in [0, 1] totaling 1 within
1e-6. Preserve zero and trace components. Resolve incomplete feeds before
execution. Check every requested option against the discovered fields.
NeqSim 3.32.0 does not expose `mixingRule` through this tool. Never discard
an unsupported option to obtain a successful response. Use a permitted
direct API with the requested settings or report the limitation.

For a natural gas phase envelope, resolve the PVT agent and the core
`neqsim-phase-envelope` skill. Check the feed on the same mole fraction
basis as runFlash. Discover `getPhaseEnvelope` first. In 3.32.0 it accepts
only `components` and `eos`. Never drop a requested mixing rule or other
option. Check the returned model, feed, convergence, warnings and point
count before using the curve. Preserve branch labels and K, °C and bara.
If a requested branch or extremum is missing, report the gap. Keep
engineering review flags even when the calculation passes.

For hydrate margins use the PVT check and hydrate screening agent.
Use local Java `runFlowAssurance` with `flowAssuranceJson.analysis` set to
`hydrateRiskMap` for the equilibrium calculation. The community screening
examples alone cannot predict a hydrate curve. In 3.32.0 use explicit
`model` (for example `CPA`), `components` on a confirmed molar basis and
either `temperature_C` and `pressure_bara` or a `profilePoints` array
of `km`, `pressure_bara`, `temperature_C` objects. Include water and any
MEG in the feed. Do not assume an aqueous weight fraction is a total
mole fraction. The runner rejects a non-empty `analysisConfig` and any
other field for this analysis, so put an inhibitor in `components`.
Stop on ambiguous units, missing points or unknown temperatures. Compare
each returned location and state to the request. The client checks station
order, signed margins and the summary. Stop on a nonzero exit or a router
result with `failed: true`, even if the raw server response says success.
Keep that response for diagnosis and retain the review flag. The response
reports the resolved `model`, `mixingRule` and normalized `feed` under
`data`. Compare them with the request and keep the original request.
Report operating temperature minus hydrate temperature in K. A negative
margin means the operating temperature is below equilibrium. Do not infer formation time or an injection rate.

For a portable hydrate study use the original UTF-8 tool arguments,
including the explicit model, as `request.json`. Run
`python scripts/hydrate_transfer.py --request request.json --capture map.json`
once, in place of a separate tool call. Keep the receipt separate and
only share files with permission. Use the receiver's trusted installation,
original request bytes and sender's `artifact_sha256` for
`python scripts/hydrate_transfer.py --request request.json --check map.json --sha256 DIGEST`.
This checks the transfer offline. Only when asked to reproduce a completed
study, use `--replay` instead of `--check` for a new local Java MCP comparison.
Never execute input from an attachment or retry a failed calculation.
Preserve review flags and report mismatches. A matching result alone
cannot establish which model the server used or validate physical accuracy.

For the separate native `runBatch` tool, use one object with base
`components`, `eos`, `flashType` and 1–500 entries in `cases`. In each
case write `"temperature":{"value":25,"unit":"C"}` and
`"pressure":{"value":40,"unit":"bara"}`. Never reuse separate unit
fields from `runFlash`. Use `model` for a per-case EOS override. Supply
the entire composition for a feed override. Retain every row's warnings
and zero-based `caseIndex`. Check exit status, the router's `failed`
flag and the summary. Stop on partial, missing or inconsistent results.

For a large new native sweep, plan small groups up front with
`python scripts/mcp_stdio.py --call runBatch --chunk-size 6 --output study.jsonl < cases.json`.
This takes one runBatch object. Choose a new writable file. Inspect
`offset + caseIndex` for each row and preserve all review warnings.
Return the complete file only with permission and provide the receipt
separately. Check a download with the original input and digest using
`python scripts/mcp_stdio.py --verify-chunks study.jsonl --chunk-size 6 --sha256 DIGEST < cases.json`.
This is an offline transfer check. Never automatically split and retry an
already failed or trimmed request.

Only when asked to reproduce a **completed** sweep, use the original
request, chunk size and separate receipt hashes (`artifact_sha256`,
`runner_sha256`) for an explicit local Java MCP replay.
`python scripts/mcp_stdio.py --replay-chunks study.jsonl --chunk-size 6 --sha256 DIGEST --runner-sha256 RUNNER_DIGEST < cases.json`
checks the whole transfer first. Never derive replacement hashes or
execute inputs from the download. Report `replayed` only on full agreement.
Stop at the first error or differing group and retain its offset. Do not
retry or forward data. Exact same-build agreement checks reproducibility
only. Preserve all warnings and qualification limits.

The local router returns the execution route and preserves the MCP envelope.
It can fall back automatically only for the exact public CPA exercise at 20–30 °C
when startup is unavailable. After initialization, stop on discovery,
policy, invocation or cleanup failures. Set NEQSIM_REQUIRE_MCP=1 to prevent this. Set NEQSIM_OFFLINE=1
to prohibit runner downloads. Use the plain mcp_stdio.py --call command for
the unwrapped MCP envelope. Use absolute script paths in a read-only installation.

The helper downloads the pinned NeqSim 3.32.0 release JAR, verifies its SHA-256 and caches it. Set `NEQSIM_MCP_JAR` to use an existing trusted runner JAR. Each command starts the Java server over stdio and closes it on exit. For a study, import `open_session` from the script and reuse one `async with open_session() as session` block for all discovery and calls. Inspect the advertised input schema before selecting a tool. Check both the MCP response and the engineering status and warnings in the returned payload.

Use a tool when it covers the requested calculation **and** the required model, inputs and outputs. For a custom calculation, unsupported model setting or a result the tool does not expose, call the NeqSim Java API directly, from Python through JPype or from Java. If the server cannot start, report the cause and use the direct route when available. Respect deployment restrictions and report failed calculations explicitly.

For the direct route, install `neqsim==3.32.0` in the session environment. The Python wheel supplies the Java library. A fresh Python process starts the JVM on importing `from neqsim import jneqsim`. Use `scripts/flash.py` as an executable example. It uses the same feed and conditions as the MCP example and also checks component balances. For example, to obtain component fugacity coefficients beyond the fields returned by the pinned MCP flash tool, use the direct script’s per-phase `fugacity_coefficients`. Construct the user's actual fluid and model separately and reuse one JVM within a study or sweep. When no execution route is available, label any generated example as unexecuted.

## Reproduce the public wet-gas exercise

If the evaluator supplies a public trial ID for this exercise, append
`--trial ID` to both commands below and use the original ID and sender's
digest for verification. Generate IDs in the receiving session before
requesting a capture with `python scripts/replay_water.py --new-trial`.
Use a different ID for each trial. Never substitute an example attachment
or derive the expected ID from the downloaded file. Require both
`trial_checked` and `transfer_checked` on the verified receipt. These checks
do not authenticate a client.

For the fixed 90/10 mol% methane/water SRK-CPA lab at 40 bara and 20, 25
and 30 °C, use `python scripts/replay_water.py --capture wet-gas.json`
with a new, writable output path. Offer the saved JSON for retrieval
and give the user the printed `artifact_sha256` separately. In a fresh
session with the same package and source pins, use
`python scripts/replay_water.py --verify wet-gas.json --sha256 DIGEST`
with the original digest. Never derive the expected digest from the
download. Report transfer as unchecked if no original digest is available.
This verifies the bytes before starting Java, checks the
pinned local Java runner and repeats all three calculations. Report
warnings, phase fractions, compositions and component residuals. Treat
a failed verification as a discrepancy. Never substitute this exercise
for different inputs. The workflow links describe discovery only.

If Python is permitted but there is no permitted solver, offer a separate
**unexecuted** case 01 request. Use a new evaluator ID and
`python scripts/replay_water.py --prepare request.json --trial ID`.
Return the file and its separate `request_sha256`. Report no calculation,
phase results or convergence. Never forward the file or convert a failed
call into a prepared success. If even Python is unavailable, give the
command as unexecuted instructions. Do not invent an attachment or digest.

Only on a separate, authorized local Java installation, add
`--request request.json --request-sha256 REQUEST_DIGEST` to the tagged
capture and verification commands above. Keep both original receipts.
Require `request_checked` in addition to the two transfer checks on
verification. A prepared request specifies Java MCP and excludes JPype.

For a tagged trial where local Python/JPype is permitted, the sender
may add `--allow-offline-jpype` to the capture command. This applies
only when already offline (`NEQSIM_OFFLINE=1`) with no cached runner.
Keep the configured cache and policy. Use the verified MCP runner
whenever available. Never switch routes after a call or a policy denial.
If the receipt says `local-jpype`, report that route explicitly. The
receiver must add `--from-jpype` to verification with the evaluator's
trial ID and the sender's digest. Only the receiving session runs MCP
in that case. Report numerical agreement separately from client or
experimental qualification.

## Use the public NeqSim workflows

Search `references/catalog.tsv` for the relevant agent or skill. It contains both core and community entries. With Python, run `python scripts/catalog.py pvt` from this skill directory to print immutable source links. The `--kind agent` and `--kind skill` filters narrow the search. Use quoted terms in any order, e.g. `python scripts/catalog.py "separator train" --kind skill`. The same ID can occur in multiple repositories. Compare their inputs and dependencies and select by pinned path. Use `--source core` or `--source community` to narrow the results. Without Python, use the relative path from the index and the corresponding repository revision in `references/sources.json` to read the file on GitHub.

Search covers IDs, descriptions and calculation bases. Use `--details` to inspect metadata and `--basis neqsim-java` to restrict results to that declared basis. Resolve a selection with `python scripts/catalog.py --resolve pvt-agent --kind agent --source community`. For a saved selection add `--revision` with its full root commit. Stop on a mismatch or missing requirement. Inspect each returned skill's own basis, including screening methods. A null basis means unclassified. Resolution alone provides no calculation evidence.

Open the selected workflow and its required skills. Use local pinned checkouts, the full public packs, or GitHub access in the session. Resolve relative links and supporting package files against the original source directory. Community agents may distinguish required skills from optional context skills. For a composition/PVT task, start with `pvt-agent` and its required `neqsim-fluid-quality-check` skill. For code-bearing skills, use the package and documented entry point at the same revision.

Report the actual engine version, model, input basis, units and numerical results. Preserve model warnings and distinguish component-balance checks from validation against measured data.

## Reuse a standalone E300 fluid in another session

For a feed equilibrium calculation put `{"temperature":"80 C","pressure":"50 bara"}` in `case.json`.
For a separator study add both `"flowRate":"10000 kg/hr"` and `"separator":"HP"`.
The same four fields work in XML, for example
`<simulation temperature="353.15 K" pressure="50 bara" flowRate="10000 kg/hr" separator="HP"/>`.
Use C, °C or K, absolute bara and kg/hr or kg/h. Omit flow and separator together for the single feed.
The feed-only case uses the engine flow basis. Interpret intensive properties only.

From the skill directory run

```sh
python scripts/e300_case.py save case.json reservoir.e300 saved.case.json
python scripts/e300_case.py run saved.case.json
```

Use an explicit trusted standalone ASCII deck without INCLUDE. Inputs and saved file each have a 2 MiB limit.
Save checks the case shape and embeds the exact deck with its SHA-256. It never overwrites an existing file.
The checksum detects accidental deck damage. It does not authenticate the file.
Run checks the pinned release, materializes a temporary deck and calls the local Java MCP runProcess tool.
Check the response for convergence, warnings and balance evidence. Saving alone does not validate EOS data.
For connected equipment start with `references/e300-train.xml` or the equivalent
`references/e300-train.json`. Both use the synthetic `references/e300-train.e300`.
The example expands the feed into HP separation, pressure reduction, heating,
LP separation, recompression and cooling. The temperature and pressure at the
root set feed defaults. Start with a Stream and list equipment after its inlets.
Use the stream name, `separator.gas`, `separator.liquid` or `unit.out` exactly once
per consumed outlet. Use absolute bara, kg/hr or kg/h, K or C and a compressor
isentropic efficiency fraction in (0, 1]. The example shows six types. The mixer example below adds a seventh.
Use the native process tool for other topologies.

```sh
python scripts/e300_case.py save references/e300-train.xml references/e300-train.e300 train.case.json
python scripts/e300_case.py export train.case.json edit.json
# Edit edit.json, then create a separate case with the original embedded deck.
python scripts/e300_case.py revise train.case.json edit.json variant.case.json
python scripts/e300_case.py run variant.case.json
python scripts/e300_case.py export variant.case.json variant.xml --format xml
```

Export writes only the specification. It can still contain sensitive process data.
Revise takes a complete replacement specification and retains the verified E300 bytes.
No session ID or original deck path is needed.

For multiple feeds, add Stream entries with their own flow rates. Each can override
temperature and pressure. A Stream without `fluidRef` uses the positional deck.
Supply each additional deck once with `--bind alias=path`. Reuse the same alias
on several feeds. The Mixer takes a JSON array of inlet names, or a comma-separated
`inlets` attribute in XML. See `references/e300-mix.json` and `references/e300-mix.xml`.

```sh
python scripts/e300_case.py save references/e300-mix.xml references/e300-train.e300 blend.case.json --bind oil=references/e300-mix.e300
python scripts/e300_case.py run blend.case.json
```

Use named decks only for the same characterization with different ZI mole fractions.
Provide one plain NCOMPS and one plain ZI block per deck. Everything outside the
ZI values must match, including component order and model parameters, except for
CRLF versus LF. To mix incompatible characterizations, stop and resolve the fluid
mapping explicitly. Never discard a fluid reference or substitute a default EOS.

The saved JSON contains **all reservoir fluid data**. Keep it in approved project storage.
Transfer only that file to a compatible session with the same release, then use the run command there.
The file stores the case definition without solved state or results. To change conditions, edit the case
fields in a copy. The synthetic regression deck comes from equinor/neqsim#5532.

### Exchange native NeqSim process JSON

Use `save` with an existing canonical E300 runProcess definition or use the
[example](references/e300-native.json). Supply each deck explicitly. The
`e300FilePath` fields must match those basenames. Never fetch a path from the
model. Use `unpack` only in approved storage because it writes all fluid data.

```sh
python scripts/e300_case.py save references/e300-native.json references/e300-train.e300 plant.case.json --bind oil=references/e300-mix.e300
python scripts/e300_case.py unpack plant.case.json plant
python scripts/e300_case.py export plant.case.json editable.xml --format xml
```

Run Java from the new plant directory so the relative paths in process.json
resolve there. Edit process.json and use
`python scripts/e300_case.py revise plant.case.json plant/process.json revised.case.json`
from the skill directory to keep the verified decks. Changes to unpacked deck
files do not change the embedded fluids. To use changed fluid data, save a new
case with explicit deck bindings.

Only the seven supported types and properties can round-trip. Use numeric K
and bara on fluid blocks, and [value, unit] properties in K, bara or kg/hr.
Use a numeric isentropicEfficiency fraction. Named fluids must share the
default conditions. Change individual feed conditions on Stream instead.
Stop if the definition cannot be preserved. Never drop a rejected setting.

## Process models across sessions

A session is temporary. For a process model the user will change or resume, build it as a NeqSim process definition (`fluid` plus ordered `process` JSON), solve it with the MCP `runProcess` tool, and ask the user where to keep the JSON: the Google Drive connector (save as a plain `.json` file, no conversion), project files, git or a local download. Never rely on files inside the session. For changes, edit the JSON and run again. For what-if studies use `runParametricStudy`. In 3.32.0 `manageSession` can also create a session from a process definition, `modify` an input and `run` it again, but the session lives only in the running server, so the saved JSON stays the record. For a professional report use the NeqSim `process-study-report` workflow: fetch only `devtools` from `equinor/neqsim` at the pinned revision with a sparse, filtered fetch (about 18 MB), `pip install python-docx matplotlib pymupdf openpyxl pyyaml`, and run `PYTHONPATH=devtools python devtools/neqsim_cli.py process-report process.json --out report --no-word` (see `docs/process-models.md`). Give the user the Word report, the PFD drawing and the validation result, and state that the basis is a draft until confirmed. In 3.32.0 a valve set to raise pressure gives `qualityGate.verdict` `failed` and a `VALVE_PRESSURE_RISE` issue under `validation` while `status` still reads `success`, and the report fails its `EQ-VALVE-DP` check. Read the quality gate and the validation, not only `status`. Give the user a fallback table or file when a host cannot show a page.  The saved file contains the full fluid composition, so keep it in approved storage. If the process uses an E300 reservoir fluid, bundle the decks with the process using `scripts/e300_case.py save` and keep that case file instead; use `revise` to change it. See `docs/process-models.md`.

## Compressor curves in process JSON (3.32.0)

Put a compressor's performance map in the process JSON of `runProcess`, in the compressor's `properties.compressorChart`, so the model stays replayable. Do not build it only in Python. The key names below are the tested form for a measured map (checked on 3.32.0 with a two-speed map and on 3.31.0 with a seven-speed map), with one row per speed line; the numbers are only a shape example:

```json
"compressorChart": {
  "chartType": "interpolate and extrapolate", "headUnit": "kJ/kg",
  "speeds": [8550, 9500], "flows": [[7000, 9958, 11452], [7745, 11065, 15491]],
  "heads": [[91.3, 83.0, 74.7], [112.8, 102.5, 71.8]],
  "polytropicEfficiencies": [[69, 78, 74], [69, 78, 66]],
  "surgeCurve": {"active": true, "flow": [7000, 7745], "head": [91.3, 112.8]},
  "stoneWallCurve": {"active": true, "flow": [11452, 15491], "head": [74.7, 71.8]},
  "useCompressorChart": true
}
```

Use actual inlet flow in m3/h, head in kJ/kg and efficiency in percent (the 3.32.0 test returned 0.789 next to a 78 point). The returned `processDefinition` writes the same keys back, so it can be stored and replayed. In 3.32.0:

- An unsupported `compressorChart` key such as `speedCurves` or `curves` is ignored, and the reply now carries a warning that names it ("Unsupported property 'compressorChart.speedCurves' on K1 was ignored"). Read `warnings` and compare the returned discharge pressure and efficiency with what the map should give.
- `useCompressorChart: true` without a map still fails with only "Failed to run unit operation". Supply a map, or leave the flag out.
- For an early screening study the server can make the map. Use `"compressorChart": {"generate": {"ratedSpeed": 9000, "designPoint": "operating", "numberOfSpeeds": 7, "option": "normal curves"}}` together with `outletPressure`, `polytropicEfficiency` and `solveSpeed: true`, or `"compressorChart": {"template": "PIPELINE"}` with a `speed`. Both ran here, returned the warning "Generated a screening compressor chart" and wrote explicit curves into `processDefinition`. A request that mixed `generate` with `template` or with `useCompressorChart` was rejected with `INVALID_COMPRESSOR_CHART`. The template run changed the achieved duty (60.2 bara and 0.84 efficiency against the requested 60 bara and 0.80). A generated map is no vendor curve: keep it labelled and replace it before any surge or capacity conclusion. See "Compressor maps in single-process JSON" in `docs/process/json_process_models_and_systems.md` at the pinned NeqSim revision.
- The `getCompressorChartAsJson()` report (`speedCurves`, `flow_m3h`, `head_kJkg`) is not the process JSON format. Convert it to `speeds`, `flows`, `heads` and `polytropicEfficiencies`.
- In Java, `generateCompressorChartFromDesignPoint(speed, flowM3h, headKJkg, efficiencyFraction, numberOfSpeeds)` takes the efficiency as a fraction (0.78, not 78). This call was read in the 3.32.0 source and not run.

Before calling a missing feature or an error a NeqSim limitation, check upstream `equinor/neqsim` master (a shallow clone is enough: read the JSON builder and `docs/process/`), because master can be ahead of the pinned 3.32.0. State which of the two you checked, and if master is also wrong or lacks the feature, open an issue and a pull request through the user's fork.

## Engineering history (opt-in)

For an engineering study where the user wants persistent history, first agree on an approved project storage path and classification. Read `references/engineering-history.md`. Use `scripts/engineering_history.py --db PATH` to create a study, record candidate, actual simulation, validation, decision and gap events, search earlier studies and export a versioned manifest. Record actual engine provenance, units, failed runs and warnings. Never claim a completed event is independently validated. Do not automatically publish history, execute stored code or transfer private records across projects. If storage is ephemeral, tell the user and offer an export to approved persistent storage. For full reports and core task workflows, continue using the existing pinned upstream skills.

## Adapt the same calculation to the audience

For teaching, search for the subject and separately for `notebook` if a lab is useful. State a learning objective, invite a prediction, explain the governing balance and show one reproducible parameter change. Explain why the result changes. Keep exercises separate from worked answers.

For engineering, state the decision, input basis and assumptions. Check convergence and relevant material and energy balances, including recycles. Show residuals with units or normalization and the acceptance criteria. Mark unavailable checks explicitly. Include a sensitivity to a decision-driving input and identify what requires independent validation before design use. Provide the rerun inputs and pinned workflow links.

For the public wet-gas exercise, read `references/water-lab.md` first. Run
`python scripts/water_lab.py worked` in a writable directory using the script's
resolved path and a new output directory. Use the same local Java MCP and
trial rules as case 01. Give learners the prediction exercise before the
results and plot. Keep `solution.md` separate. Return `case.json` for replay
with its receipt, keeping the original trial ID and digest for the receiver.

Use `python scripts/catalog.py "characterization composition" --kind agent --details`
in the extracted package to search workflow descriptions as well as IDs.
Read the JSON lines for pinned paths, required skills and optional context.
Skip agents with `missing_required_skills`. If `missing_context_skills` is
present, omit only the affected optional steps and state the limitation.
Resolve every required skill before execution. A match is a candidate, not
evidence of execution or permission.

## Coordinate a field study

Run `python scripts/orchestrate.py --plan "reservoir to export optimization report"`
to compose the requested roles from the local catalog. Read the selected agent
instructions and required skills at their recorded revisions when applying a
plan. The plan is an ordered handoff, not evidence of separate model invocations.
Use the host's authorized specialist execution mechanism when available.
If that mechanism is absent, perform the steps in this session and state that.

For the **synthetic reference case only**, run
`python scripts/orchestrate.py --field OUTPUT_DIRECTORY`. Start with the
in-session MCP feed flash. Continue locally with JPype for the coupled equipment
model. Give the user the HTML report, SVG, CSV and replay JSON. The study
requires both local runtimes. Do not substitute this fixture for a user's
specific field. Empty feasible sets require reporting the failed constraints.

## Subsea network (SURF) studies

For subsea wells, flowlines, loops, risers, injection lines or an umbilical tied
back to a host, resolve the core `surf-design-study` agent and its required
skills with `python scripts/catalog.py surf`. No MCP tool runs this study in
3.32.0. (`runProcess` takes a small `fluid`, `nodes` and `elements` network
for an isothermal single-fluid pressure and flow check. Only its `two-wells`
example was run.) Use local Python/JPype with the `surf-study` toolkit from the pinned
`devtools`, fetched as for the process report. Run `--demo` first. Tell the
user these 3.32.0 limits before starting. Injection wells are liquid water
only. The specification check refuses a gas injection or gas lift fluid,
so such a line cannot be studied. A study needs at least two concepts. One
case can take several minutes, and the demo took about 17 minutes here.
The demo and a production-only layout without templates gave drawings and a
report. A ring or parallel lines were not run on 3.32.0. If a drawing or the
report fails, give tables from the solved dataset and say what is missing.
Never report a non-converged service as a result. Keep the specification and
output in approved storage. See `docs/surf-studies.md`.

## Present a solved flowsheet

Check the host's preview capabilities before promising interaction. When a
trusted local HTML preview is available, show the flowsheet and stream table
from the same solved revision together. Otherwise attach the HTML for offline
viewing and show an SVG or PNG plus the stream table and CSV. In text-only
clients give the table and artifact links. Keep tags and units identical.
Check truncation.omitted before using a report. A 22-unit test flowsheet
exceeded the 3.32.0 reply limit. The server kept `report` and omitted
`processDefinition`, `pythonScript` and `utilizationSnapshot`. For a larger
flowsheet set `"includeStreamSummary": true` in the process definition. The
reply then has `operatingReport.streams` and `operatingReport.equipment`
(pressure, temperature, flows, duties and power) and no compositions,
`report` or `processDefinition`, so keep your own copy of the definition.
Never infer missing values or publish a case to an external viewer. Label a saved snapshot with its
run time and regenerate both views after a change.

## Lab reports and constrained studies

The 3.32.0 runner lists characterizeFluid, checkProductSpecs and
runOptimization. Discover them in the active server and read each schema
before calling them. Here only characterizeFluid was run, once, on an
invented composition. Treat all three as untested for a real study.

For a PVT laboratory report, plan the intake first with
`python scripts/orchestrate.py --plan "Whitson fluid characterization report"`
using the actual request. Start with `pvt-agent` for sample evidence and
contamination review. Hand the original sources, disposition, assay and
test protocols to `fluid-characterization-agent`. Use its pinned
`neqsim-pseudocomponent-split-characterization` workflow. If no method is
specified, ask for it. Hold unresolved samples for review. The 3.32.0
`pvt_study.py` toolkit runs Pedersen and the Whitson gamma model. Whitson
needs `gamma_alpha` and `gamma_eta_g_mol` from the user or the laboratory.
The toolkit has no defaults, so ask for them and never assume a shape.
Never substitute a screening split or the other method. A Whitson run on
the bundled synthetic oil completed and failed its fit limits against a
synthetic reference that the Pedersen run reproduces. This shows the route
runs, not that it is accurate. After a reviewed intake,
use `neqsim-lab-report-to-e300` for applicable E300 export checks. See
[the lab workflow](references/lab-to-e300.md). Resume any downstream process
request only with the reviewed fluid.

For optimization confirm
the bounds, product methods and utility prices first. Reject a missing
product result and report optima on bounds explicitly.

## Study handoff

Catalog queries match IDs, descriptions and recorded calculation bases.
Near matches and code-search suggestions go to stderr. A missing name can
be a literature reference. Ask for the model, paper or equation before
substituting a similarly named routine. In particular Ulleberg in an
electrolyzer context does not identify a PVT method.

For lab intake, long studies and export follow
[the study checklist](references/study-handoff.md). Agree the classification
and destination before persisting any fluid, deck, plots, logs or model.

For reservoir forecasts, network timeouts and Flow summary replay, follow
[the OPM and well-network handoff](references/reservoir-handoff.md).
Check runtime capabilities before sending a model.
