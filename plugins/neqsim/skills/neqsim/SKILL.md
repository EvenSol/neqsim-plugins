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

The local router returns the execution route and preserves the MCP envelope.
It can fall back automatically only for the exact public CPA exercise at 20–30 °C
before invocation. Set NEQSIM_REQUIRE_MCP=1 to prevent this. Set NEQSIM_OFFLINE=1
to prohibit runner downloads. Use the plain mcp_stdio.py --call command for
the unwrapped MCP envelope. Use absolute script paths in a read-only installation.

The helper downloads the pinned NeqSim 3.31.0 release JAR, verifies its SHA-256 and caches it. Set `NEQSIM_MCP_JAR` to use an existing trusted runner JAR. Each command starts the Java server over stdio and closes it on exit. For a study, import `open_session` from the script and reuse one `async with open_session() as session` block for all discovery and calls. Inspect the advertised input schema before selecting a tool. Check both the MCP response and the engineering status and warnings in the returned payload.

Use a tool when it covers the requested calculation **and** the required model, inputs and outputs. For a custom calculation, unsupported model setting or a result the tool does not expose, call the NeqSim Java API directly, from Python through JPype or from Java. If the server cannot start, report the cause and use the direct route when available. Respect deployment restrictions and report failed calculations explicitly.

For the direct route, install `neqsim==3.31.0` in the session environment. The Python wheel supplies the Java library. A fresh Python process starts the JVM on importing `from neqsim import jneqsim`. Use `scripts/flash.py` as an executable example. It uses the same feed and conditions as the MCP example and also checks component balances. For example, to obtain component fugacity coefficients beyond the fields returned by the pinned MCP flash tool, use the direct script’s per-phase `fugacity_coefficients`. Construct the user's actual fluid and model separately and reuse one JVM within a study or sweep. When no execution route is available, label any generated example as unexecuted.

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
This compact input supports only a feed or one separator. Use the standard process tool for other flowsheets.

The saved JSON contains the **full reservoir fluid**. Keep it in approved project storage.
Transfer only that file to a compatible session with the same release, then run the second command there.
The file stores the case definition without solved state or results. To change conditions, edit the case
fields in a copy. The synthetic regression deck comes from equinor/neqsim#5532.

## Engineering history (opt-in)

For an engineering study where the user wants persistent history, first agree on an approved project storage path and classification. Read `references/engineering-history.md`. Use `scripts/engineering_history.py --db PATH` to create a study, record candidate, actual simulation, validation, decision and gap events, search earlier studies and export a versioned manifest. Record actual engine provenance, units, failed runs and warnings. Never claim a completed event is independently validated. Do not automatically publish history, execute stored code or transfer private records across projects. If storage is ephemeral, tell the user and offer an export to approved persistent storage. For full reports and core task workflows, continue using the existing pinned upstream skills.

## Adapt the same calculation to the audience

For teaching, search for the subject and separately for `notebook` if a lab is useful. State a learning objective, invite a prediction, explain the governing balance and show one reproducible parameter change. Explain why the result changes. Keep exercises separate from worked answers.

For engineering, state the decision, input basis and assumptions. Check convergence and relevant material and energy balances, including recycles. Show residuals with units or normalization and the acceptance criteria. Mark unavailable checks explicitly. Include a sensitivity to a decision-driving input and identify what requires independent validation before design use. Provide the rerun inputs and pinned workflow links.

For the public wet-gas exercise, read `references/water-lab.md` first. Run
`python scripts/water_lab.py worked` in a writable directory using the script's
resolved path and a new output directory. Share the generated files as requested.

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

## Present a solved flowsheet

Check the host's preview capabilities before promising interaction. When a
trusted local HTML preview is available, show the flowsheet and stream table
from the same solved revision together. Otherwise attach the HTML for offline
viewing and show an SVG or PNG plus the stream table and CSV. In text-only
clients give the table and artifact links. Keep tags and units identical.
Check truncation.omitted before using a report. Never infer missing values
or publish a case to an external viewer. Label a saved snapshot with its
run time and regenerate both views after a change.

## Lab reports and constrained studies

Discover characterizeFluid, checkProductSpecs and runOptimization in the
active server before calling them. They are experimental and may be absent
from the pinned release. For a PVT report use neqsim-lab-report-to-e300
when the catalog provides it. Otherwise follow the local Java route in
[the lab workflow](references/lab-to-e300.md). For optimization confirm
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
