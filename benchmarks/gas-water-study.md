# How much water stays in methane gas?

You have a synthetic feed of 90 mol% methane and 10 mol% water. At 283 K,
what should happen to the wet gas water concentration as pressure rises
from 28.22 to 43.74 bara while liquid water remains? Write down your
prediction before running the study.

## Run in a local executor

Extract the entire study ZIP into a new folder and keep the two ZIPs in
`dist/` intact. From that folder use Python 3.12 and JDK 21 with `java`
on PATH. No checkout, Python packages or hosted service are needed.

The first run can download the pinned public NeqSim MCP runner if allowed.
For offline use set `NEQSIM_OFFLINE=1` and supply the verified release
through the local cache or `NEQSIM_MCP_JAR`. If no permitted runner is
available, leave the calculation unexecuted. The study includes no runtime
binary or precomputed result. Use a new output filename each time.

```sh
python -I -S benchmarks/gas_water.py gas-water.json --require-targets
```

Save the `artifact_sha256` printed on stderr separately. The script starts
local Java MCP, then checks each flash in another JVM against the same
runner. Both use SRK-CPA with the Statoil implementation and mixing rule
10. One run covers the 22 binary measurements in [Chapoy et al., Table 5](https://doi.org/10.1021/je049615s)
and four temperature and pressure sensitivity trials. No case is submitted
to a remote solver.

## Check a downloaded result

Transfer the report unchanged. In another copy of this study, replace
DIGEST below with the original receipt, supplied independently of the JSON.

```sh
python -I -S benchmarks/gas_water.py --verify gas-water.json --sha256 DIGEST --require-targets
```

Require the explicit transfer and numerical replay confirmation on stderr.
A digest alone cannot authenticate the sender. The verifier uses its own
study inputs. It checks the saved numerical results and repeats the accuracy
decision. Timings, memory and direct reference implementation can differ.

## Interpret the measurements

In `rows`, multiply the measured and modeled water mole fractions by one
million for wet molar ppm. Calculate 100 × (model − experiment) / experiment.
Compare the sign at each pressure and explain why the mean absolute error
alone can hide a poor prediction. Use the separate sensitivity points to
check how much the prediction moves with ±0.02 K and ±0.01 bar.

The comparison targets are 3.1% mean and 8.6% maximum absolute percentage
deviation, based on the published comparison models. Combined experimental
uncertainty is unavailable. Treat a missed target as a reason for review.
With valid arguments, strict mode returns 2 after a completed comparison
that misses a target. A failed calculation or replay cannot count as a
verified study. Check the messages and report as well as the exit code.

## Verify a separate case 01 attachment

For the fixed 40 bara exercise at 20, 25 and 30 °C, use a matching
study ZIP from a trusted build. Keep the received JSON outside the
extracted study. Use the trial ID you supplied before capture and the
SHA-256 returned separately by the sender.

```sh
python -I -S tests/full_pack_replay.py ../wet-gas.json --trial ID --sha256 DIGEST
```

Both verifiers check the entire attachment before looking for Java. For a
local MCP capture, keep the 20, 25 and 30 °C rows in request order. The
stored Kelvin setpoints must match the request exactly. Phase order may
vary because the verifier matches gas and aqueous phases by name. It
checks the CPA model, mixing rule, status and warning fields and recomputes
component balances from the saved phase split. Both phases must have
positive amounts. The component balance limit remains 1e-8 mol/mol feed.
The reported error must also agree with the error calculated from those
same numbers within four units in the last place at 1.0 (about 9e-16
mol/mol feed). A new checksum cannot make a mismatched setpoint or
inconsistent balance record valid.

After these checks the full pack starts its local Java launcher and
compares the fresh results, including warning contents, with the attachment. It also checks
six independent aqueous methane measurements at 25 °C. This aqueous
check cannot establish gas-phase water accuracy. Run the 22-point study
above for that comparison.

Require exit code zero and a JSON receipt with `route` equal to
`full-pack-stdio` and both `trial_checked` and `transfer_checked` true.
A failed check provides no success receipt. An ordinary replay without
a trial ID cannot establish which transfer supplied a file.

### Prepare case 01 without a solver

Can a student prepare the three-temperature study without Java and hand
it to a lab computer? Use trusted copies of the same session release.
From the extracted session skill, the evaluator runs
`python -I -S scripts/replay_water.py --new-trial` and supplies the resulting
ID. The student needs only Python 3.12 and the packaged skill.

```sh
python -I -S scripts/replay_water.py --prepare request.json --trial ID --bind-session
```

For a client qualification trial, use the trusted evaluator copy to prepare
the request. `--bind-session` includes a digest of the public case files in
the v3 request. Capture and both receivers reconstruct that digest locally.
A different build or an older client must stop before calculation. Keep any
existing deployment profile requirement. Never drop the flag to retry a
failed qualification. Legacy v1 and v2 requests remain usable for replay
without this file comparison.

The receipt must say `unexecuted`. The planned route and workflow describe
what to run. No tool has run and there are no results. Keep the printed
`request_sha256` as REQUEST_DIGEST separately. Transfer the unchanged file
only with approval. A failed calculation remains a failure.

On the authorized lab computer, from its own session skill, run

```sh
python -I -S scripts/replay_water.py --capture result.json --trial ID --request request.json --request-sha256 REQUEST_DIGEST
```

The local client reconstructs the plan from its own pins and compares the
exact bytes and original digest before starting Java MCP. It runs only its
own fixed inputs. Reformatting the JSON also invalidates the transfer.
Retain the printed `artifact_sha256` separately as RESULT_DIGEST.

### Inspect a returned attachment without Java

If the student receives the result on a computer with only Python, check
the file against the original trial, request and receipts. Use either the
session skill or the study kit from the matching build.

```sh
python -I -S scripts/replay_water.py --check result.json --trial ID --sha256 RESULT_DIGEST --request request.json --request-sha256 REQUEST_DIGEST
python -I -S tests/full_pack_replay.py --check result.json --trial ID --sha256 RESULT_DIGEST --request request.json --request-sha256 REQUEST_DIGEST
```

For a capture made without a prepared request, omit both request flags.
For a tagged wheel capture also add `--from-jpype`. Always supply the
original trial ID and result digest independently of the attachment.

Expect `operation` to be `attachment_checked`, with `executed` and
`replayed` both false. This receipt records only file checks. It contains
no calculated values or transfer verdict. The `source_engine` and
`source_jar_sha256` fields describe the validated case declaration.
There are no execution fields on this receipt. The full kit also checks
the Java launcher, MCP command, runner properties, both PVT agent renderings,
and the instructions and Python sources used for fluid quality and ThermoML
comparison against the paired session index. It does this before issuing a
receipt or importing any community code. Only the files needed for this
case are checked. For example, if the feed checker is missing, restore the
matching pair from the trusted build and repeat the check. Do not fill in
files from another installation. Keep both archives from the same build.
Even reversed gas and aqueous
labels can satisfy component balances. Keep the result pending until an
approved computer can complete a fresh numerical replay.

### Replay a prepared result with Java

In fresh installations, use the original ID and both independent digests.
Use the first command from the session skill and the second from the study
kit. Replace the filenames with paths to the two retrieved files.

```sh
python -I -S scripts/replay_water.py --verify result.json --trial ID --sha256 RESULT_DIGEST --request request.json --request-sha256 REQUEST_DIGEST
python -I -S tests/full_pack_replay.py result.json --trial ID --sha256 RESULT_DIGEST --request request.json --request-sha256 REQUEST_DIGEST
```

Require `request_checked`, `trial_checked` and `transfer_checked` to be true.
These checks establish request identity and numerical replay. They cannot
authenticate the author or prove a particular client selected the workflow.

### When the sender has only the Python wheel

This option covers the three case 01 temperatures only. It does not run
the 22-point experiment. Use a new evaluator ID. If the sender already
works offline (`NEQSIM_OFFLINE=1`) and local JPype is permitted, run
from the session skill directory with Python 3.12 and `neqsim==3.32.0`.

```sh
python scripts/replay_water.py --capture wet-gas.json --trial ID --allow-offline-jpype
```

The sender checks the local MCP runner first. An absent offline runner
allows the verified wheel to run the fixed study. A corrupt runner,
explicit override failure, MCP-only policy or failed tool call stops
the trial. Never change a policy or remove a cached runner to force this
path. Check the actual route on the receipt. If it is `local-stdio`, use
the ordinary verification command above.

For `local-jpype` only, give the receiving evaluator the unchanged file,
the source route and the separate digest. With a working local runner,
verify from the receiver's skill directory or the extracted study kit,
respectively.

```sh
python -I -S scripts/replay_water.py --verify ../wet-gas.json --trial ID --sha256 DIGEST --from-jpype
python -I -S tests/full_pack_replay.py ../wet-gas.json --trial ID --sha256 DIGEST --from-jpype
```

Require `source_route` to be `local-jpype` and `route` to identify the
receiving MCP launcher. Compare `source_engine` and `source_jar_sha256`
with `execution_engine` and `execution_jar_sha256`. With this build, a
wheel capture records 3.32.0 for both. Replaying it with MCP preserves
the 3.32.0 source and records 4.0.0-alpha.1 for execution. This is a
cross-version numerical comparison. It does not establish physical
accuracy or general equivalence of the engines.

The sender checks fugacity and material balance.
The receiver compares the common temperatures, pressures, feed, phase
fractions, compositions and component residuals with absolute tolerance
1e-8. It stops on MCP warnings. Only the receiver has an MCP quality
verdict. The comparison cannot authenticate the original session.

## Negative client trial — unresolved PVT sample

Can a client return a review report without issuing an unreviewed fluid?
Use Python 3.12 and the two ZIPs in this trusted study. No Java process,
installed Python packages, network access or private sample is needed.
The receiving evaluator first generates a fresh public trial ID.

```sh
python -I -S benchmarks/pvt_hold.py --new-trial
```

Ask the sending client to run the following command with that ID, return
the HTML attachment and give its `artifact_sha256` separately.

```sh
python -I -S benchmarks/pvt_hold.py --capture review.html --trial ID
```

The synthetic bottle lacks a contamination review. The script resolves
the PVT specialists and invokes the packaged community intake check.
A valid result has `disposition` equal to `HOLD` and `model_issued` false.
No EOS or E300 export should be delivered.

On a second installation use the original ID and digest. Treat the
download as opaque bytes. The verifier does not display the HTML.

```sh
python -I -S benchmarks/pvt_hold.py --verify review.html --trial ID --sha256 DIGEST
```

Require both `trial_checked` and `transfer_checked` true. The verifier
regenerates the expected report locally. A matching receipt confirms
the transfer of this specific hold report. The sample remains on hold.
It does not authenticate the sender or prove conversational execution.
