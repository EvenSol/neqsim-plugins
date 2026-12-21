# The public wet-gas exercise

Read this before running, capturing or verifying the fixed methane and water exercise (case 01), with or without a trial ID. Run the commands from the skill directory.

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

### Managed sessions

For example, if `NEQSIM_MCP_PROFILE=ENTERPRISE` and the offline cache
is empty, expect an error requiring local MCP and no result file.
`--allow-offline-jpype` cannot override deployment settings. Restore
the approved runner and start a new trial. Keep the failed attempt.

The fallback check recognizes non-desktop and unknown NeqSim profiles,
non-stdio Quarkus profiles, MCP API keys, admin tokens, explicit runner
paths and the corresponding JVM profile or credential properties.
It cannot discover every external policy. Set `NEQSIM_REQUIRE_MCP=1`
when the installation requires server execution. Enforce access in
the deployment itself. The client checks cannot authenticate callers.

When an industrial profile is explicitly configured, both session clients
ask the newly initialized local runner for its active mode before sending
case inputs. This read-only check runs once per JVM session, including the
Python full-pack replay command. It sends no case data. A missing, failed
or contradictory response stops the study without a direct retry. The
check does not change the profile or enforce authorization on later calls.
An unconfigured public session makes no extra tool call.

For a managed transfer, prepare the request with the approved profile
already configured. For example, after generating a fresh trial ID, run

```sh
NEQSIM_MCP_PROFILE=ENTERPRISE python scripts/replay_water.py --prepare request.json --trial ID
```

Keep the request digest separately. Check that the preparation receipt
says `required_profile` is `ENTERPRISE`. Both capture and replay require
the same profile configured independently on the receiving host. Compare
each execution receipt's `verified_profile` with the original requirement.
The file cannot select the host profile. A mismatch stops execution.
`--check` can inspect the transfer offline without verifying a running JVM.

These requests use `neqsim.wet-gas.request.v2`. Older receivers reject
them. Requests prepared without an explicit profile and all previous
v1 requests remain unbound. Prepare a fresh trial for managed evidence.
Keep each study kit together with its matching session package.

For a synthetic Enterprise trial in an approved POSIX shell, run

```sh
export NEQSIM_MCP_PROFILE=ENTERPRISE
python scripts/replay_water.py --capture enterprise-wet-gas.json
```

Use a new filename and keep the original capture receipt. A receipt
is not a signed assertion of identity or permission.
NeqSim 3.32.0 defaults unknown modes to desktop.
The session scripts reject unknown or conflicting names before launch.
Use `NEQSIM_MCP_PROFILE` for portability. A single unquoted uppercase
`-Dneqsim.mcp.profile` assignment in `JAVA_TOOL_OPTIONS` or
`JDK_JAVA_OPTIONS` must agree with the environment. The session rejects
that property in `_JAVA_OPTIONS` or `NEQSIM_MCP_JAVA_OPTS` because it
cannot rely on these settings reaching the runner.

Keep secrets out of all JVM options. Java can print options to stderr.
The session rejects explicit NeqSim admin token and API key properties.
Use deployment-managed secret settings. This check cannot sanitize
arbitrary JVM arguments, argument files or external launcher logs.
