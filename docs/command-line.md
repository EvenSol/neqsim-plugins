# Command-line reference

The plugin's scripts can be run directly, without a chat client, from the session skill directory (`plugins/neqsim/skills/neqsim` in this repository, `skills/neqsim` in an installed package). This page holds the detailed examples for testers and integrators. New users can start from the [plugin page](../plugins/neqsim/README.md).

The MCP route needs Java 21 or newer and Python 3.10 or newer, with no Python packages to install.

```sh
python scripts/local_first.py runFlash --require-mcp < references/methane-water.json
```

The first run downloads and verifies the NeqSim 4.0.0-alpha.2 runner. The bundled client works without the Python MCP SDK and is also used when the host has a different major SDK version preinstalled. Use `python scripts/mcp_stdio.py --batch TOOL` with a JSON array of cases to run a sweep in one Java process. Run `python scripts/mcp_stdio.py --doctor` to see the Java version, the runner, the installed wheel and a `next_steps` list of what is missing. A command that cannot start prints one line that names the missing part. In PowerShell replace `< FILE` with `--input FILE`. For offline use, cache the verified runner first and set `NEQSIM_OFFLINE=1`. For multi-call SDK sessions and direct Java calculations through Python, install `mcp==1.29.0` and `neqsim==3.32.0` in a virtual environment.

## Allow more time for a long simulation

The bundled `mcp_stdio.py` client waits 120 seconds per MCP request by default.
For a longer solve, set `NEQSIM_MCP_TIMEOUT_SECONDS` to a positive whole
number of seconds before starting the client.

```sh
NEQSIM_MCP_TIMEOUT_SECONDS=300 python scripts/mcp_stdio.py --call runFlash < references/methane-water.json
```

This setting applies to each request in a batch. It leaves the Python MCP SDK
and server limits unchanged. A tool call that times out may already have run.
Check the server state before repeating it. The client does not retry the call.

## Check a local fallback

Use the following public example from the skill directory when testing
with an empty offline runner cache and the pinned Python wheel installed.

```sh
echo '{"components":{"water":0.1,"methane":0.9},"temperature":293.15,"temperatureUnit":"K","pressure":40,"pressureUnit":"bara","eos":"CPA","flashType":"TP"}' | python scripts/local_first.py runFlash
```

The router tries local Java MCP first. If startup is unavailable and
local fallback is permitted, expect `local-jpype`, about 687 ppm mol
water in gas and a `loaded_runtime_sha256` in the result. The direct
adapter accepts only this feed, model, units, pressure and TP flash
with temperatures from 293.15 to 303.15 K. JSON objects and JSON strings
can both specify the feed. Editing the example file cannot authorize
another case. Use `--require-mcp` when testing the MCP route alone.

The direct check compares the loaded model and flash classes with the
Java library in the 3.32.0 wheel. Its checksum differs from the server
runner's checksum. If a notebook already loaded another JAR, use a fresh
process with the pinned wheel. Once the server has initialized, a failed
discovery, denied tool, failed invocation or cleanup error stops the run.
None of these authorizes a direct retry.

## Check the request before a sweep

Use one value per JSON field. For example, for 90 mol% methane and
10 mol% water at 40 bara, keep the single `"eos": "CPA"` in the supplied
example. To compare CPA and PR at the same conditions, send two cases
from the skill directory.

```sh
python -c 'import json; case=json.load(open("references/methane-water.json")); print(json.dumps([case, dict(case, eos="PR")]))' | python scripts/mcp_stdio.py --batch runFlash
```

With the pinned 3.32.0 runner at 20 °C, CPA returns about 687 ppm mol
water in gas. PR returns about 526 ppm mol and flags this mixture for
engineering review. Preserve that warning. These are model predictions.

The local command-line clients reject duplicate fields and nonfinite
JSON numbers before execution. For `runFlash` this includes a composition
encoded as a JSON string. A malformed request anywhere in the batch
stops the entire batch before the first call. Solver errors during a
valid sweep are reported per case. Check each response before using it.

## Can I specify a different mixing rule for the wet-gas flash?

First run `python scripts/mcp_stdio.py --describe runFlash`. The 3.32.0
tool has seven inputs and no `mixingRule` argument. For example, the
following request must stop before the flash, even though the underlying
binding can accept it and use the CPA default.

```sh
python -c 'import json; print(json.dumps(dict(json.load(open("references/methane-water.json")), mixingRule=1)))' | python scripts/local_first.py runFlash
```

Expect a nonzero exit and `Fields not advertised by runFlash: mixingRule`.
Use a permitted direct API that implements the requested option and check
the model and mixing rule used. Do not delete the option to get a result.

Supply mole fractions as numbers from 0 to 1, including explicit zeros.
The client checks the total against 1 with an absolute tolerance of 1e-6,
matching the [community feed check](https://github.com/equinor/neqsim-community-skills/blob/d3b5a597f6a3f14c3f2bc44e31ecd7f817092c9d/skills/pvt/neqsim-fluid-quality-check/src/fluid_quality_check/checker.py).
For example, 0.90 methane and 0.01 water leave 0.09 unspecified. Confirm
the missing fraction before running. For a confirmed binary 90/10 mol%
feed send 0.90 and 0.10. The client never rescales the inputs.

These checks apply to the plugin router and the SDK and bundled CLI
commands. The raw Java server and custom SDK calls retain their own
behavior. Field names and required inputs come from the connected local
runner. A batch checks all cases before sending the first calculation.

## Compare wet-gas temperatures in one runBatch call

The server tool `runBatch` takes **one** argument object. The CLI option
`--batch runFlash` instead sends a list of individual flash requests.
The two input formats differ. For the native tool, save this public case
as `sweep.json` and run
`python scripts/local_first.py runBatch --require-mcp < sweep.json`
from the session skill directory.

```json
{
  "components": {"methane": 0.9, "water": 0.1},
  "eos": "CPA",
  "flashType": "TP",
  "cases": [
    {"temperature": {"value": 20, "unit": "C"}, "pressure": {"value": 40, "unit": "bara"}},
    {"temperature": {"value": 25, "unit": "C"}, "pressure": {"value": 40, "unit": "bara"}},
    {"temperature": {"value": 30, "unit": "C"}, "pressure": {"value": 40, "unit": "bara"}},
    {"temperature": {"value": 20, "unit": "C"}, "pressure": {"value": 40, "unit": "bara"}, "model": "PR"}
  ]
}
```

Expect about 687, 920 and 1219 wet molar ppm water for CPA. The final PR
comparison at 20 °C gives about 526 ppm with an applicability warning.
Inspect each row's `qualityGate`, even when the summary reports success.
These are release-specific numerical checks.

The [3.32.0 BatchRunner](https://github.com/equinor/neqsim/blob/1c7032b2a4e9c9494b2bd131f116dc0f424300c7/src/main/java/neqsim/mcp/runners/BatchRunner.java)
overlays each case on the base flash. The [FlashRunner](https://github.com/equinor/neqsim/blob/1c7032b2a4e9c9494b2bd131f116dc0f424300c7/src/main/java/neqsim/mcp/runners/FlashRunner.java)
reads `model` inside a case. A nested `eos` can silently leave the base
model in effect. A bare temperature means kelvin and bare pressure means
bara. Use the explicit quantity objects above. Separate `temperatureUnit`
and `pressureUnit` fields belong to `runFlash` only. A case composition
replaces the whole feed. For PH, PS or TV, give the corresponding
`enthalpy`, `entropy` or `volume` in each applicable case.

The client checks the entire input before dispatch. After a call, require
a zero exit code and check the router's `failed` flag. Keep the original
response for diagnosis. A partial result uses zero-based
`summary.failedCaseIndices`. Identify the failed rows and review the cause
before a new calculation. Do not treat the remaining rows as a complete
sweep or silently retry through a different route.

## Save a larger sweep without losing rows

A 30-case wet-gas request can exceed the 3.32.0 runner's default response
limit. The server may report 30 successful solves and omit all results.
Plan smaller groups **before** execution. From the session skill directory,
use the four-row `sweep.json` above to make a new 31-case test. Repeat
the three CPA temperatures ten times and keep the last PR comparison.

```sh
python -c 'import json; b=json.load(open("sweep.json")); b["cases"]=b["cases"][:3]*10+b["cases"][3:]; print(json.dumps(b))' > large.json
python -I -S scripts/mcp_stdio.py --call runBatch --chunk-size 6 --output study.jsonl < large.json
```

Use a new filename on a writable local filesystem supporting hard links.
One Java session receives five groups of six and a final group of one.
The client prechecks the entire request and keeps the 500-case limit.
Each JSON line contains the group's arguments, original MCP response,
zero-based `offset` and overall `total`. Add `offset` to each response's
`caseIndex` to recover the original position. Row 30 should preserve the
PR applicability warning. The example size is specific to these results.
Larger fluids can need fewer cases per call.

A failed, partial or trimmed reply stops the study. The client never
retries or changes the server limit. Earlier calls may have executed.
Only share a complete file after exit zero. It contains feed compositions
and full results. Use approved storage and retain the request and printed
receipt separately, including the runner hash and `artifact_sha256`.

On a second installation, replace DIGEST with the sender's original
`artifact_sha256`. Supply the original request and group size.

```sh
python -I -S scripts/mcp_stdio.py --verify-chunks study.jsonl --chunk-size 6 --sha256 DIGEST < large.json
```

Expect `transfer_checked`, 31 cases and six groups. This verifies the bytes,
requested inputs, order and result coverage without Java. It cannot
authenticate the sender or establish physical accuracy.

To check whether a completed sweep reproduces, request a separate local
Java MCP run. Use the original request, group size and both hashes from
the sender's receipt. Do not compute replacement hashes from the download.
Replace RUNNER_DIGEST with `runner_sha256`.

```sh
python -I -S scripts/mcp_stdio.py --replay-chunks study.jsonl --chunk-size 6 --sha256 DIGEST --runner-sha256 RUNNER_DIGEST < large.json
```

The client checks the entire transfer before starting the pinned runner.
It executes only the supplied original request. Expect `replayed` for all
31 cases in six groups. A failed call or difference stops the run. An
offset of 6 means the first differing group begins at the seventh case.
Keep the original file and investigate differences before using the results.

This is a same-build reproducibility check. It compares the JSON values
exactly, including units, compositions, warnings and review status. It
ignores object key order, phase name order and provenance clock readings.
Small numerical differences across machines can fail this check. Agreement
does not establish independent physical accuracy.
