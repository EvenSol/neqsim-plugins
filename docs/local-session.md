# Run inside the current session

Use the Claude or ChatGPT executor first. Local means inside the execution
environment provided by the host. For a cloud session, that environment can
be a cloud sandbox. It does not imply execution on the user's laptop.
Do not enter confidential data unless that environment is approved.

The public package contains no calculation endpoint. The MCP route needs
only Python 3.10 or newer and Java 21 or newer in the executor, and no Python
packages. It was run here with Python 3.11, 3.12 and 3.13. Install
neqsim==3.32.0 for the direct Python route and the field study, and
mcp==1.29.0 only for multi-call SDK sessions. To see what a host has, run

```sh
python scripts/mcp_stdio.py --doctor
```

It prints the Java found and its version, whether the verified runner is
cached, the installed neqsim wheel and a `next_steps` list, and exits 0 only
when the MCP route is ready. When Java, the runner or the wheel is missing,
each command prints one line that names it and says that nothing was
calculated. In the installed skill directory, run the following commands
using a writable output path.

```sh
python scripts/local_first.py runFlash < references/methane-water.json
python scripts/orchestrate.py --plan "reservoir to export process optimization report"
python scripts/orchestrate.py --field field-study --power-kw 1800 --return-kg-h 2500
```

The first command attempts session-local Java MCP over stdio. The launcher
downloads a checksum-verified runner once. For offline sessions, pre-stage
the dependencies, cache the runner and set NEQSIM_OFFLINE=1. An explicit
NEQSIM_MCP_JAR is an operator-trusted override. The automatic direct fallback
is limited to the explicit public wet-gas fixture and startup failures.
Set NEQSIM_REQUIRE_MCP=1 to stop instead. No business case is forwarded.
The SDK route requires mcp 1.x. Without it, or with another major version
preinstalled by the host, the bundled standard-library client is used.
The scripts add their own directory to the import path, so hosts that set
PYTHONSAFEPATH=1 need no PYTHONPATH. For several cases of one tool, run
`python scripts/mcp_stdio.py --batch runFlash < cases.json` with a JSON array
of argument objects. One Java process serves the whole array.
When the model or output is unsupported, construct the exact case locally
through the full API. Respect denials and engineering error responses.

To skip the MCP server for a whole session, the user tells the assistant in the
chat ("Use the native NeqSim API only in this session, no MCP"). The assistant
then calls NeqSim through Python/JPype or Java and states the route and version
for each result. This is a session instruction, not an environment variable.
`NEQSIM_REQUIRE_MCP=1` does the opposite (no direct fallback).

## Transfer an E300 process

Use the [paired JSON](../plugins/neqsim/skills/neqsim/references/e300-train.json)
and [XML](../plugins/neqsim/skills/neqsim/references/e300-train.xml) inputs with the
[synthetic SRK deck](../plugins/neqsim/skills/neqsim/references/e300-train.e300).
The component properties come from equinor/neqsim#5532. The methane, propane,
PS1 and PS2 mole fractions are 0.70, 0.10, 0.15 and 0.05.
Run from the extracted skill directory in an approved environment.

```sh
python scripts/e300_case.py save references/e300-train.json references/e300-train.e300 train.case.json
python scripts/e300_case.py run train.case.json
```

By default the 0.1.15 package's pinned 3.32.0 runner uses a private temporary
deck during the final command. NeqSim 3.32.0 includes
[merge c8fc8749](https://github.com/equinor/neqsim/commit/c8fc8749f48e7edbf29d5e798e5c111be75ee049),
which combines the checksum-verified embedded E300 envelope from
[merge d2f1fe7e](https://github.com/equinor/neqsim/commit/d2f1fe7e41bef87d8933e5791f0a3e05de3ee775)
with MCP preflight validation for the default and named fluids. The pinned
runner therefore also accepts
`run train.case.json --inline-e300`. With it the connected train and the
two-fluid mixer example gave the same report in path and inline mode.
Inline mode sends each verified deck as
`{"text": "...", "sha256": "..."}` inside the canonical process JSON. It does
not create a temporary deck and never retries through path-based mode if the
runner rejects the contract.

Set `NEQSIM_MCP_JAR` only to an operator-trusted runner. CI still builds
c8fc8749 unchanged and retains the runner, its checksum and path-versus-inline
evidence for 14 days. That artifact is qualification evidence, not an official
release. The default stays path-based in 0.1.15, so existing installations
continue to work unchanged. Fresh ChatGPT, Claude and Copilot installs remain a separate
qualification step; runner-level and archive-level comparisons do not claim
signed-in cross-client acceptance.

The qualification workflow also builds the public session ZIP from its pinned
sources, checks its ChatGPT/Codex, Claude and Copilot-facing manifests, extracts
it to a fresh directory and runs the packaged `e300_case.py`. Equivalent compact
JSON and XML inputs must create the same saved case and all path/inline reports
must match. The retained archive, runner and evidence form a review artifact,
not a published release or a substitute for installation through each client.

The inline E300 workflows run for relevant pull requests and pushes to `main`,
and can also be started with `workflow_dispatch`. Each retained evidence file
records the checked-out plugin commit, workflow event, ref and run ID. The
artifact name includes the exact plugin commit so merged-default evidence
cannot be confused with a pull-request candidate. This still does not turn the
candidate runner into an official release.

Transfer only `train.case.json` to a fresh session with the same release. It contains
the entire fluid definition. Run the second command again or use
[export and revise](../plugins/neqsim/skills/neqsim/references/e300-cases.md)
to change equipment conditions without the source deck. Use plain UTF-8 XML without
declarations, nested properties or directives. JSON uses a process array and a type
field for each element. Unknown fields, ambiguous connections and incompatible units
fail before launching Java. Existing compact feeds and single separators remain valid.
A saved connected case requires a plugin with connected equipment support.

At 80 °C and 50 bara with 10,000 kg/h feed, the 3.32.0 reference gives
259.3764 kg/h of LP gas at 10 bara after heating to 370 K.
The regression compares material and energy flows across both separators, the
valve and heater, ending before recompression. Raising isentropic efficiency from
0.75 to 0.81 should reduce compressor power. These checks test replay consistency
and conservation. They do not independently validate the fluid properties.
The packaged test also constructs the train with Java ProcessSystem via the
pinned NeqSim wheel at 10 and 12 bara LP pressure. From the checkout, set
NEQSIM_CASE_NATIVE=1 and NEQSIM_CASE_SCRIPTS to the absolute path of the
extracted skill scripts, then run `python tests/test_e300_case.py`.
Gas rate and compressor power use absolute tolerances of 0.00001 kg/h and
0.00001 kW, respectively. Heater and cooler duties use 0.1 W.

### Combine two feeds without changing characterization

The [JSON](../plugins/neqsim/skills/neqsim/references/e300-mix.json) and
[XML](../plugins/neqsim/skills/neqsim/references/e300-mix.xml) examples use
the previous synthetic SRK deck for the north stream and the original
[synthetic composition from #5532](../plugins/neqsim/skills/neqsim/references/e300-mix.e300)
for the south stream. Both are at 50 bara. The south stream overrides the
80 °C default with 40 °C. The mixer feeds an equilibrium separator.

```sh
python scripts/e300_case.py save references/e300-mix.json references/e300-train.e300 blend.case.json --bind oil=references/e300-mix.e300
python scripts/e300_case.py run blend.case.json
python scripts/e300_case.py export blend.case.json edit.xml --format xml
# In edit.xml change the south flowRate to 2000 kg/hr and keep fluidRef="oil".
python scripts/e300_case.py revise blend.case.json edit.xml reduced.case.json
python scripts/e300_case.py run reduced.case.json
```

| North kg/h | South kg/h | Mixer outlet °C | Separator gas kg/h |
|---:|---:|---:|---:|
| 6000 | 4000 | 66.535 | 1326.373 |
| 6000 | 2000 | 71.751 | 1401.908 |

The test checks the native Java mixer temperature, gas rate, total mass, four
component balances and adiabatic energy balance. It deletes the supplied deck
copies before replay. Values above are regression references for 3.32.0
and are unchanged from 3.31.0.

Use a unique lowercase alias starting with a letter and up to 47 additional
letters, digits, underscores or hyphens. Omit fluidRef for the default deck.
A named deck must be used, and each reference must resolve. Several streams
may reuse a deck. Connect each outlet only once. Use a JSON array for mixer
inlets or a comma-separated XML attribute. Order equipment after its inputs.

The v2 file embeds each named deck and its SHA-256 alongside the default
deck. The v1 single-deck format remains readable. Revisions retain the deck
set. Export excludes deck data. Keep the whole case within 2 MiB. Use plain
standalone ASCII decks with one NCOMPS and one ZI block. Supply a mole
fraction per component summing to one within 1e-8. Decks must match outside
the ZI values after normalizing CRLF to LF for comparison only. Even spacing
differences elsewhere are rejected. This conservative check prevents implicit
pseudo-component or EOS changes. Recycles, cross-EOS mapping and solver
restart remain outside this local workflow.

### Exchange a native runProcess definition

The [native two-feed example](../plugins/neqsim/skills/neqsim/references/e300-native.json)
describes the same mixer as the compact examples above. Start in the extracted
skill directory with an approved local workspace.

```sh
python scripts/e300_case.py save references/e300-native.json references/e300-train.e300 plant.case.json --bind oil=references/e300-mix.e300
python scripts/e300_case.py unpack plant.case.json plant
```

The new directory contains process.json, default.e300 and fluid-oil.e300.
Keep them together and run the following Java code from that directory with
NeqSim 3.32.0 on the classpath. The JVM resolves relative deck paths from
its working directory. Use the self-contained case for transfer to a plugin.

```java
String json = java.nio.file.Files.readString(java.nio.file.Paths.get("process.json"));
var result = neqsim.process.processmodel.ProcessSystem.fromJsonAndRun(json);
if (!result.isSuccess()) {
  throw new IllegalStateException(result.getErrors().toString());
}
var process = result.getProcessSystem();
```

From the skill directory, use these independent commands for different purposes.

```sh
# Export only operating data and topology.
python scripts/e300_case.py export plant.case.json editable.xml --format xml
# After editing process.json, reuse the original verified fluid data.
python scripts/e300_case.py revise plant.case.json plant/process.json revised.case.json
# After editing deck files, explicitly supply the new fluid data.
python scripts/e300_case.py save plant/process.json plant/default.e300 replacement.case.json --bind oil=plant/fluid-oil.e300
```

| Native field | Required representation |
|---|---|
| fluid and each named fluids entry | e300FilePath, numeric temperature in K and pressure in bara |
| e300FilePath | A distinct basename matching a supplied deck. Use ASCII letters, digits, underscores, dots and hyphens, starting with a letter, digit or underscore |
| process | Ordered array of the seven supported unit types, with the same inlet and fluidRef rules as compact cases |
| properties | Numeric pairs with K, bara or kg/hr and a scalar fractional isentropicEfficiency where applicable |
| Feed-only calculation | A single Stream named feed without properties |

Named fluid defaults must match the primary fluid. Set feed-specific conditions on
the stream. Save compares the reconstructed native definition with the input before
writing. Extra fields, unrepresented controls, unsupported unit conversions and
EOS overrides are rejected. The importer does not resolve model-supplied paths.
Unpack requires a new directory and writes the verified deck bytes with generated
names. This operation includes private data, unlike a specification-only export.

The [native tests](../tests/test_e300_native.py) move both example projects,
run ProcessSystem and ProcessRunner, then check the repacked reports. Packaged CI
also removes the unpacked project before replaying through the STDIO server.

## Study handoff

The planner selects roles from a supported vocabulary, resolves pinned
requirements, orders prerequisite skills and rejects ambiguous dependencies.
The reference workflow runs deterministic calculations in one session.
It does not start multiple LLMs. An authorized host may assign specialists
using the plan. Check each role's required inputs and predecessor outputs
before accepting its handoff. Never claim completion from the plan alone.

The reference case runs an SRK feed check over stdio and uses the Java API
for WellFlow, Beggs–Brill hydraulics, separation, recycle and export.
It assumes a synthetic dry gas-condensate fluid, fixed flowing bottomhole
pressure, isothermal segments, 75% recompression and 78% export compressor
isentropic efficiencies. The two prescribed pressure snapshots do not form
a history-matched reservoir simulation. MP choices are 8, 12 and 16 bara.
Reject absolute mass errors above 0.001 kg/h, per-component discrepancies
above 1e-6 mol/s or host energy residuals above 0.001 kW. Report infeasibility
rather than selecting a rejected point. The numerical limits test internal
consistency only.

Open report.html for a printable report or use a local HTML-to-PDF renderer.
The vector schematic, stream CSV and case JSON share the same study results.
The schematic omits instrumentation and mechanical specifications.

## Optional HTTP qualification

From the source checkout run `python tools/check_http.py`. It starts the
pinned server on IPv4 loopback, exercises Streamable HTTP with the public
CPA fixture and stops the child. This tests transport without deploying a
service.

Only after the operator has approved the endpoint and the data, supply
NEQSIM_HOSTED_URL and a short-lived NEQSIM_HOSTED_TOKEN through the host
secret manager. Use `python tools/check_http.py --approved-hosted-test`
for the public fixture only. It requires HTTPS, checks for anonymous
access denial and disables redirects. This tool is separate from the
session package. Never embed a credential in a prompt or the repository.
The organization supplies TLS, token validation, tenant authorization,
data policies and resource limits. A successful probe cannot qualify
these controls by itself.

## Lab intake, long-running JPype studies and export

Follow the [study handoff checklist](../plugins/neqsim/skills/neqsim/references/study-handoff.md)
for uploaded PDF checks, approved hosts, isolated execution, job completion,
static figures and a hashed manifest. Treat compositions and E300 decks
with the same access controls as process JSON. Project storage needs approval.

For external OPM runs, yearly CSV exchange and long network solves, use
[the reservoir handoff](../plugins/neqsim/skills/neqsim/references/reservoir-handoff.md).
