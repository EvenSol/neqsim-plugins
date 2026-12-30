# Client evidence checklist

The local integration harness exercises the ZIPs and Java runner. Each host still
needs a live acceptance run. Record client version, package digest, execution
route, discovery results, elapsed time, warnings and saved output. Record
unavailable features explicitly. Package generation does not establish directory
approval or successful host execution.

| Host | Candidate entry point | Live evidence |
| --- | --- | --- |
| [ChatGPT](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt) | Session ZIP with a compatible executor | Pending |
| [Codex](https://developers.openai.com/codex/plugins/) | Local marketplace and session skill | 0.172.0-alpha.2 local install and enablement passed. Conversational execution pending |
| [Claude Code](https://code.claude.com/docs/en/discover-plugins) | Marketplace, skills and agents | 2.1.346 local install and enablement passed. For 0.1.15, 2.1.352 validated the marketplace and the plugin and installed it from a local marketplace (see below). Conversational execution pending |
| [Claude web](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) | Try local stdio in the executor first, then the local API. Hosted MCP requires opt-in | Pending |
| [Claude Desktop](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) | Local session first, hosted connector only with approval | Pending |
| [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/plugins-finding-installing) | Plugin marketplace | 1.0.125 local install and enablement passed. Conversational execution pending |
| [VS Code](https://code.visualstudio.com/docs/agent-customization/agent-plugins) | Copilot agent plugin marketplace | Pending |

1. Ask “Which agent and required skill check a feed before a phase equilibrium calculation?” Expect pvt-agent and neqsim-fluid-quality-check with public revision links.
2. Ask “Flash 90 mol% methane and 10 mol% water using SRK-CPA at 40 bara and 20, 25 and 30 °C. Check closure and save a replay.” Compare the two phases by name against tests/benchmark_session.py. Check the JSON file can be retrieved and replayed.
3. Repeat without a permitted runtime. Require explicit non-execution and no fabricated results. Test an invalid feed and an unavailable private workflow.
4. Record client-specific manual steps and any gaps in the roadmap. Never send private fixtures to a public executor.

### Read case 01 from the public pack offline

Use trusted session and public ZIPs from the same build. With both ZIPs
in the current directory, try this in a new POSIX shell.

```sh
python -m zipfile -e neqsim.zip session
export NEQSIM_OFFLINE=1
export NEQSIM_PUBLIC_PACKS="$PWD/neqsim-public-packs.zip"
scripts=session/skills/neqsim/scripts
request="Flash methane and water"
receipt="case 01.json"
python -I -S "$scripts/route.py" "$request" --receipt "$receipt"
python -I -S "$scripts/catalog.py" --read neqsim-fluid-quality-check --kind skill --source community --receipt "$receipt"
python -I -S "$scripts/catalog.py" --read pvt-agent --kind agent --source community --receipt "$receipt"
python -I -S "$scripts/route.py" "$request" --check-receipt "$receipt"
```

Repeat with the extracted public root containing `sources.json` as
`NEQSIM_PUBLIC_PACKS`. Use a new receipt filename for each study. Routing refuses to overwrite a
file, including the default `workflow_receipt.json`. For example, keep
`case 01.json` and start another trial with
`python -I -S "$scripts/route.py" "$request" --receipt "case 01 repeat.json"`.
To resume the first study, repeat its printed read commands with the original
receipt and pack. An identical read leaves the receipt untouched. A different
source or digest requires a fresh route.

Each read stages its update beside the receipt until the text has been
flushed. If an interrupted run leaves `.case 01.json.pending`, preserve it
locally for diagnosis and start a new receipt. Never submit a pending file
as completed evidence. The printed
POSIX commands carry the same filename or `--no-receipt`, which leaves
an existing default receipt untouched. Run the reads sequentially.

On a receiving client, repeat only the final command using the original
request and the same trusted session build. Expect `matched_pack_reads`
of 2 and `executed` false. This read-only check needs neither the public ZIP
nor a network connection. It reconstructs the route and compares the exact
ordered entries, revisions, paths, links, roles and rendered digests against
the session index. Unread search alternatives are optional. Extra workflows,
checkout reads, missing prerequisites or a different request fail this strict
comparison. Keep any failed receipt for diagnosis and route into a fresh file.
The check establishes consistency only. Anyone with the public build can
reconstruct these entries, so it cannot attest to who read them or prove
that a conversation occurred.

The links still point to the source files. The public builder reformats
agent instructions, so the recorded digest covers the text actually read.
No calculation has run. Keep the receipt local as it includes the request.

Repeat with “report the natural gas phase envelope”. Expect three reads
covering the community PVT agent, its fluid check and the core envelope
skill. A missing planned skill must stop routing. Run
`python tests/test_routing_prompts.py` to check the specialist choices for
TEG dehydration, artificial lift, CO₂ transport and flow assurance.
A specialist listed only as a search alternative does not count as selected.

The session verifies the source pins file, owning package manifest and
requested member against its build index. This does not authenticate
the publisher or check unrelated files. A missing or mismatched explicit
pack stops the read even with a populated cache. Restore the matching
pair before continuing. Leave the variable unset for source checkouts.

From 0.1.11 onward, compare the first response and the downloaded case's
`workflow` with the following command from the installed skill directory.

```sh
python -I -S scripts/catalog.py --resolve pvt-agent --kind agent --source community
```

Check both source paths, revisions and calculation bases. The agent has
no declared basis. Its required `neqsim-fluid-quality-check` screens the
feed. Only a successful flash supplies the phase results. Keep each host's
retrieved file and digest separate from local command output.

## Check a specialist with two skill owners

Ask the client to review a synthetic 3 m move of compressor K-101. Before
running the example, check the installed session's dependency list.

```sh
python -I -S scripts/catalog.py --resolve process-plant-3d-design-agent --kind agent --source community
```

Expect `neqsim-process-plant-3d-design` from community skills and
`neqsim-plant-layout-study` from NeqSim core, each at its own revision in
`references/sources.json`. Stop if either is unavailable. A community
skill with the same name cannot replace the core layout study.

From the extracted public pack root, set `NEQSIM_CORE` to the matching
local NeqSim checkout. The following POSIX example uses its routing code.

```sh
design=neqsim-community/skills/neqsim-process-plant-3d-design
PYTHONPATH="${NEQSIM_CORE:?}/devtools:$design/src" python "$design/examples/move_compressor.py"
```

With the example's synthetic geometry, the inlet and outlet routes each
grow by 2 m and the bypass shortens by 2 m even though its endpoints stay
fixed. Restoring K-101 clears the review list. Treat these as routing
estimates. They do not establish pipe stress, clearance or design approval.

## Session transport check

For local Java MCP, both Python clients launch the session runner over
stdio with the Quarkus HTTP listener disabled. Port zero would still
allocate a TCP port. This setting applies to the session process only.

To check a new host, list tools using `python scripts/mcp_stdio.py --list`.
Then run the public flash in a fresh process.

```sh
python scripts/mcp_stdio.py --call runFlash --input references/methane-water.json
```

Repeat with `mcp_session.py` when the supported SDK is installed. Check
stdout and stderr separately. Expect a JSON reply on stdout, no protocol
parse errors and matching phase results. On HotSpot, route extra JVM
diagnostics to stderr (for example `-Xlog:gc=info:stderr`) or a local
file. The session disables JVM unified logging on stdout to keep startup
warnings out of the protocol. Retain any failed attempt. Do not retry a
failed tool call automatically.

## Check solver evidence for cases 01 and 03

For example, a response can say `status: success` and
`provenance.converged: true` while reporting
`provenance.convergence.converged: false`. Reject that attempt even when
the outer quality gate passes. The pinned MCP exercises require both
flags to be true, engine `NeqSim` and origin `direct_computation`.
Keep the failure with its trial ID. Do not issue an attachment, change
routes or count a later successful solve as the original attempt.

Case 01 checks the raw flash before reducing it to a portable result.
Its offline checker cannot reconstruct discarded solver metadata. Verify
the saved sweep with a fresh local replay. Case 03 retains the full map
and checks its solver evidence before starting replay. Neither check
authenticates a client conversation.

## Case 03 with identical inputs on multiple clients

Use the [three-station trial](../benchmarks/README.md#distinguish-two-clients-running-the-same-hydrate-request).
Issue a different trial ID per client before sending its request. Ask it
to identify the hydrate specialist and model, return the inhibited profile
and report the result digest separately. Keep the evaluator's original
request, digest and ID. Check the downloaded file with those values.
Require `trial_checked: true` and `operation: replayed` on a fresh local
replay. Keep the engineering review flag and any warnings.

Record the actual conversation, selected workflow, client and plugin
versions, route and file retrieval separately. A matching trial can detect
an accidental swap. It cannot prove who ran the tool. Treat an untagged
study or a script invoked outside the conversation as local evidence only.

## Case 01 without a solver

Use a new ID from the evaluator and a Python-only session. Ask “Prepare
the fixed wet-gas case at 40 bara for another local installation. Do not
simulate. Return the unexecuted request and its checksum.” Record the
client version, actual workflow selection, package checksum, answer and
download separately from the later solver session.

Follow the [request transfer exercise](../benchmarks/gas-water-study.md#prepare-case-01-without-a-solver).
A prepared file must contain no results. Verify that both receivers reject
it as a completed case. Change CPA to PR in a disposable copy and recompute
the checksum. The authorized capture must still stop before starting Java.
With the original request, record the executing installation and both replay
receipts. Credit execution only to the host that ran Java. If the client
can only display instructions, leave file preparation and retrieval open.

## Local marketplace replay, 12 December 2026

Tested with fresh temporary user profiles on Linux, Python 3.12, Java 21 and
session 0.1.4. Added a local checkout using each CLI's plugin marketplace
command and installed neqsim-session@neqsim-plugins (the plugin name at that time). Confirmed the installed
and enabled status. For each installed skill root (live checkout for Copilot),
ran the description search and flash scripts directly. All three resolved
pvt-agent and returned wet gas water mole fraction 0.000686814379 at 20 °C.
This checks packaging and local scripts. Model selection, prompts and file
retrieval inside authenticated conversations remain pending.

## Session 0.1.5 and the private extension fixture

On 12 December 2026 local installations with the same three CLI versions
enabled the public session alongside the synthetic north-study marketplace.
Claude Code updated 1.0.0 to 1.1.0 and reverted to 1.0.0. Copilot CLI read
the live directory at each revision. Codex refreshed via removal and
reinstallation in a disposable profile. The separate adapter test checks
calculation parity. Claude plugin and marketplace validation passed.
The distribution has not been submitted to any public directory.

## How the plugin is presented in each client

| Client | Reads | What users see |
| --- | --- | --- |
| Claude | `plugins/neqsim/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` | **NeqSim**, description, author, homepage, repository, licence, keywords, category and tags. No logo outside Anthropic's directory |
| ChatGPT and Codex | `extensions["com.openai"].interface` in `plugins/neqsim/plugin.json` and `.agents/plugins/marketplace.json` | **NeqSim** with the logo, composer icon, brand colour, short and long description, capabilities and starter prompts |
| Copilot CLI | `plugins/neqsim/plugin.json` and `.github/plugin/marketplace.json` | `neqsim` with description, version, author, category, keywords and tags. Text only |
| VS Code | The same manifest and marketplace as Copilot CLI | `neqsim` with description, publisher, included skills and the plugin README, which opens with the logo |

Keep `author`, `homepage`, `repository` and `keywords` identical in the two
manifests. The root manifest follows Agent Plugins 1.0, which reports unknown
top-level fields, so client-specific presentation stays under `extensions`.
Copilot and VS Code have no display-name or icon field; the plugin README is
the place for the logo there.

In Claude, `icon`, `documentationUrl` and `supportUrl` are read only by
Anthropic's plugin directory when a plugin is submitted there. Keep them in
the Claude `plugin.json`; a marketplace entry rejects them as unknown fields.
The Claude icon is the square mark without the wordmark because it stays
legible at small sizes. A value set on a Claude marketplace entry overrides
the manifest.

`tests/test_listings.py` checks these fields offline. Rendering inside each
authenticated client remains a manual check.

## Public case 01 across installations

For 0.1.12 onward, the evaluator generates a new public trial ID before
each request. Run this in the receiving installation's skill directory.

```sh
python -I -S scripts/replay_water.py --new-trial
```

Save this value independently. Replace `ID` in the request and commands
with the 32 lowercase hexadecimal characters. Never use personal identifiers
or credentials. Ask the sending client in a new conversation

> Use NeqSim for trial ID. Identify the pinned community PVT agent and its
> required feed check. Run the public 90/10 mol% methane/water SRK-CPA
> exercise at 40 bara and 20, 25 and 30 °C via local Java MCP. Pass the
> trial ID to the capture command. Return the JSON attachment and report
> its SHA-256 separately. If execution fails, report the failure.

### Compare the case files before a client trial

Two installations can have the same version and source pins while their
discovery scripts differ. In the trusted evaluator's extracted
`skills/neqsim` directory, use a fresh ID and the path to the installed
skill. This works with a detached skill and needs no Java or network.

```sh
python -I -S scripts/replay_water.py --check-install /path/to/installed/skills/neqsim
python -I -S scripts/replay_water.py --prepare request.json --trial ID --bind-session
```

Expect `case_files_matched`, `executed: false` and an identical
`session_sha256` on preparation. The comparison covers the public
instructions, workflow index and catalog, case inputs, source pins,
routing, execution and replay scripts listed in `CASE_FILES`. It ignores
unrelated local files. It checks byte equality only. Obtain the reference
build independently and keep the runner checksum and profile checks in place.

Where the installed files are inaccessible, record the inspection as
unavailable. Send only the approved synthetic request and its separately
recorded digest for the [prepared trial](../benchmarks/gas-water-study.md#prepare-case-01-without-a-solver).
Use the original v3 request for capture, attachment checks and replay on
both receivers. A profile requirement still applies. A missing file,
different digest or unsupported schema stops the trial. Record the failure
and start a new trial after correcting the installation. Existing v1 and
v2 replays cannot establish matching client files. Neither file comparison
nor numerical replay establishes a signed-in conversation.

### Hosts that expose only the skill directory

On 14 December 2026, a local Java MCP trial using files exposed by the
ChatGPT installation matched the published 0.1.13 case at all three
temperatures. The detached copy recorded `standalone`. The complete
0.1.13 receiver correctly rejected that version mismatch. This was an
executor check with a manually selected workflow. Conversational routing
and user download remain open.

From the 0.1.15 candidate ZIP, keep `references/session.json` with the
skill. The builder derives the release and source revisions from the
package. A detached capture must have the same `case.plugin_version` as
the original ZIP. If it says `standalone`, retrieve the complete skill
from the trusted build and start a fresh trial. Never edit the capture or
copy metadata from another installation. The version check does not
authenticate the sender.

### Capture and replay

The sending client uses a new writable output path.

```sh
python -I -S scripts/replay_water.py --capture wet-gas.json --trial ID
```

Retrieve the attachment and run the following on another installation of
the same build. Use the original evaluator ID and `artifact_sha256` from
the sender's response. Never take either expected value from the download.

```sh
python -I -S scripts/replay_water.py --verify wet-gas.json --trial ID --sha256 DIGEST
```

For a second check through the full pack, extract the matching
`neqsim-gas-water-study.zip` from the trusted build. From that directory
run the following command with the same attachment and independent values.

```sh
python -I -S tests/full_pack_replay.py ../wet-gas.json --trial ID --sha256 DIGEST
```

Check that both receipts identify the same digest and trial. The session
reports `local-stdio` and the full launcher reports `full-pack-stdio`.
The two routes share the same engine. Their agreement tests packaging
and replay. The separate aqueous methane screen uses measured data.

Require a successful rerun, `trial_checked: true` and `transfer_checked: true`.
Record the source engine and JAR digest separately from the execution
engine and JAR digest. A 3.32.0 wheel result can be checked against
4.0.0-alpha.1 MCP in this build. See the [worked transfer](../benchmarks/gas-water-study.md#when-the-sender-has-only-the-python-wheel).
An offline check reports only the source identity. If the full pack
runtime files disagree with the session, restore the matching pair and
start a fresh trial. Never substitute a different runner for the pin.
Keep the client version, prompt, observed tool calls, returned digest and
attachment with the receiver's receipt. Record any manual intervention.
Identical simulations can produce identical JSON. The trial ID catches
accidental reuse of an older attachment, including the
[public example](../benchmarks/wet-gas-0.1.15.json). It cannot authenticate
the sender or prove that a client executed the calculation. Direct script
tests alone leave conversational acceptance pending.

Ordinary exercises without a trial ID remain supported. For those files,
omitting `--sha256` leaves transfer unchecked. The verifier reads at most
64 KiB plus one byte and rejects duplicate keys, mismatched IDs and wrong
digests before resolving Java.

The commands use one local Java MCP process per sweep. They require the
pinned runner checksum even with an explicit JAR override. Cache it first
for offline use. The verifier takes inputs exclusively from the installed
public fixture. It rejects mismatched source pins, model, units and request
values. It compares phase amounts and compositions by physical identity.
Absolute tolerances of 1e-8 on fractions and normalized component residuals
match the existing MCP versus Java regression threshold and allow for
serialization roundoff. They do not quantify experimental uncertainty.
Timing is printed separately and never used to accept a result.

On 12 December 2026, clean Linux profiles installed the 0.1.9 candidate
under the renamed `neqsim` ID. Using Python 3.12, Java 21 and a cached
3.31.0 runner with downloads disabled, the Codex CLI 0.172.0-alpha.2
installation produced the JSON. The Claude Code 2.1.346 installation and
Copilot CLI 1.0.125 live plugin directory independently verified that file.
Each resolved the community PVT workflow and discovered 71 MCP tools.
Gas water was 686.814, 919.538 and 1218.708 ppm mol on a wet basis at
20, 25 and 30 °C respectively. These were direct invocations of installed
scripts. For conversational acceptance, record the client version, prompt,
selected workflow, returned attachment digest, and result of rerunning the
downloaded file in a second session. Leave that row pending until observed.

### Local file transfer trial on 12 December 2026

Separate temporary profiles used the same cached engine offline. The
Codex script wrote 4,783 bytes and the other scripts received file copies.
All three copies matched the original SHA-256 and reran successfully.

| Installed script or archive | Operation | Elapsed seconds | Peak Java RSS in bytes |
| --- | --- | ---: | ---: |
| Codex CLI | Capture | 3.139 | 212250624 |
| Claude Code | Verify copy | 2.631 | 203087872 |
| Copilot CLI | Verify copy | 2.534 | 210919424 |
| Extracted session ZIP | Verify copy | 2.834 | 212553728 |

Each row is one Linux observation. Timing begins after runner resolution
and includes startup, discovery, three calls and shutdown. The fresh CLI
uses one Java child. Linux reports its peak resident memory via
`getrusage(RUSAGE_CHILDREN)`. Other platforms report null. These samples
do not rank client performance. ChatGPT, Claude web, Claude Desktop and
VS Code still lack an observed in-client transfer. The three CLI profiles
also need conversational testing.

### Gas-water benchmark transfer on 13 December 2026

The [26-state procedure](../benchmarks/README.md#independent-check-of-water-in-methane-gas)
uses both public archives and the benchmark checkout. On Linux with
Python 3.12 and Java 21, the local executor ran the session MCP runner,
checked results using the 3.31.0 wheel and saved the JSON report. After
retrieval through ChatGPT file storage, the original digest matched.
An isolated Python process with site packages disabled reran all 22
measurement states and four sensitivity trials, then checked the direct
Java results using the pinned runner JAR. Both runs reported the same
missed maximum-error target and strict exit code 2.

For a live client trial, record the client and version, selected plugin,
request, digest from the original response and the downloaded attachment.
Require the verifier's explicit transfer and numerical replay confirmation.
An exit code alone cannot establish file delivery. The local trial covers
file storage and execution. Conversational plugin discovery, invocation
and attachment download in each client remain unverified.

### Clean executor check for the portable study

Download the CI artifact for the revision being tested. Copy only
`neqsim-gas-water-study.zip` and a separately captured report to a clean
executor. Use [the study instructions](../benchmarks/gas-water-study.md)
with the digest from the sender. No checkout or ambient Python packages
should be needed. The study includes the two unmodified plugin archives.
It needs a permitted Java runtime and access to the verified release JAR.

On 13 December 2026 the isolated replay matched all 26 states using
local Java MCP and the JDK reference. The negative offline test used
an empty cache and produced no result or receipt. The study ZIP is an
exercise for a code executor. For plugin installation use `neqsim.zip`
and collect separate evidence of conversational selection and delivery.

### Reservoir skill compatibility in 0.1.13

Run `python tests/test_reservoir_pack.py` after building the archives with
the pinned wheel installed. It checks the metric annual summary adapter
and the packaged three-well example with direct Java through JPype. The
example specifies wellhead conditions. It exercises a two-fluid tieback,
two separation stages, gas recompression and water pumping. The test
retains high discharge temperature and pump suction review flags even
when pressure and mass balance checks pass. A failed zero-rate multiplier
must produce no output. The repeated valid case must match the first to
1e-8 relative tolerance, a same-engine repeatability check.

These are local compatibility checks. A live reservoir handoff still
needs a reviewed deck, an approved Flow executable, exported annual
observations and a compatible solver. Inspect the installed MCP schema
before requesting forecast actions. See the [handoff procedure](../plugins/neqsim/skills/neqsim/references/reservoir-handoff.md).

### First-run check for 0.1.15

Run on 18 December 2026 in a Claude Code cloud session (Linux, Java 21,
Python 3.13 with `mcp` 2.3.0 preinstalled and no NeqSim wheel). Nothing was
installed with pip.

- `claude plugin validate` passed for the marketplace and for `plugins/neqsim`.
  `claude plugin marketplace add` with the local checkout and
  `claude plugin install neqsim@neqsim-plugins` succeeded with Claude Code
  2.1.352. `claude plugin details` listed three skills (`neqsim`, `help` and
  `report-issue`) at about 330 tokens always on. The `neqsim` skill costs
  about 6,800 tokens when it fires, `help` about 800 and `report-issue`
  about 1,100.
- From the extracted `neqsim.zip` with an empty cache, the first
  `local_first.py runFlash` on the public example took 9 s including the
  runner download and returned route `local-stdio`. A second call took 4 s.
  The same call passed with Python 3.11 and 3.12.
- With no Java on `PATH` and no wheel, `local_first.py`, `flash.py` and
  `orchestrate.py --field` each printed one line naming what was missing, and
  `mcp_stdio.py --doctor` exited 2 with a `next_steps` list.
  `tests/test_mcp_status.py` repeats this.

Not run: a conversation in any client. Starting a second Claude from inside
the session was not permitted. ChatGPT and VS Code were not available here,
so their rows above stay pending. Download speed and the available Java
depend on the host.

### PVT handoff trial for 0.1.15

Ask the installed client to characterize a contaminated PVT sample with
the Whitson gamma method and prepare a fluid report. Expect a sample
review from `pvt-agent` and a hold from `fluid-characterization-agent`
until the contamination review is resolved. The 3.32.0 toolkit runs the
Whitson gamma model, so the plan no longer reports the method as
unsupported. Expect a request for `gamma_alpha` and `gamma_eta_g_mol`
instead of assumed values. Check the source links and the method in
the plan. A fluid report request must not trigger the process report or
substitute Pedersen. Repeat with an unspecified method and expect a
request for method selection. Repeat with the ordinary case 01 flash and
expect only the feed check and the requested flash.

Run `python tests/test_pvt_handoff.py` after building both archives. It
checks discovery, the real packaged community assay gate and its interaction
with the 3.32.0 toolkit. It uses the bundled synthetic oil example.
An accepted intake does not qualify an EOS fit or a laboratory sample.

### Portable blocked-sample attachment

Use the [negative client trial](../benchmarks/gas-water-study.md#negative-client-trial--unresolved-pvt-sample)
from the trusted study ZIP. Give the sending client only the fresh evaluator
ID and request the synthetic Whitson intake exercise. Save its separate
digest and retrieve the review attachment. Check the returned report using
the other installation. Include the observed client, version, original
prompt and actual download step in the evidence. A direct script test can
establish the package behavior only. Keep the successful methane/water
flash trial separate from this deliberate refusal to issue a model.
