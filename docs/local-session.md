# Run inside the current session

Use the Claude or ChatGPT executor first. Local means inside the execution
environment provided by the host. For a cloud session, that environment can
be a cloud sandbox. It does not imply execution on the user's laptop.
Do not enter confidential data unless that environment is approved.

The public package contains no calculation endpoint. Install Python 3.12,
Java 21, mcp==1.29.0 and neqsim==3.31.0 in the executor. In the installed
skill directory, run the following commands using a writable output path.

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

Transfer only `train.case.json` to a fresh session with the same release. It contains
the entire fluid definition. Run the second command again or use
[export and revise](../plugins/neqsim/skills/neqsim/SKILL.md#reuse-a-standalone-e300-fluid-in-another-session)
to change equipment conditions without the source deck. Use plain UTF-8 XML without
declarations, nested properties or directives. JSON uses a process array and a type
field for each element. Unknown fields, ambiguous connections and incompatible units
fail before launching Java. Existing compact feeds and single separators remain valid.
A saved connected case requires a plugin with connected equipment support.

At 80 °C and 50 bara with 10,000 kg/h feed, the 3.31.0 reference gives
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
copies before replay. Values above are regression references for 3.31.0.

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
