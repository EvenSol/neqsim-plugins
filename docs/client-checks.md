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
| [Claude Code](https://code.claude.com/docs/en/discover-plugins) | Marketplace, skills and agents | 2.1.346 local install and enablement passed. Conversational execution pending |
| [Claude web](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) | Try local stdio in the executor first, then the local API. Hosted MCP requires opt-in | Pending |
| [Claude Desktop](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp) | Local session first, hosted connector only with approval | Pending |
| [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/plugins-finding-installing) | Plugin marketplace | 1.0.125 local install and enablement passed. Conversational execution pending |
| [VS Code](https://code.visualstudio.com/docs/agent-customization/agent-plugins) | Copilot agent plugin marketplace | Pending |

1. Ask “Which agent and required skill check a feed before a phase equilibrium calculation?” Expect pvt-agent and neqsim-fluid-quality-check with public revision links.
2. Ask “Flash 90 mol% methane and 10 mol% water using SRK-CPA at 40 bara and 20, 25 and 30 °C. Check closure and save a replay.” Compare the two phases by name against tests/benchmark_session.py. Check the JSON file can be retrieved and replayed.
3. Repeat without a permitted runtime. Require explicit non-execution and no fabricated results. Test an invalid feed and an unavailable private workflow.
4. Record client-specific manual steps and any gaps in the roadmap. Never send private fixtures to a public executor.

For candidate 0.1.11, compare the first response and the downloaded case's
`workflow` with the following command from the installed skill directory.

```sh
python -I -S scripts/catalog.py --resolve pvt-agent --kind agent --source community
```

Check both source paths, revisions and calculation bases. The agent has
no declared basis. Its required `neqsim-fluid-quality-check` screens the
feed. Only a successful flash supplies the phase results. Keep each host's
retrieved file and digest separate from local command output.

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

From the installed skill directory, use a new writable path for the first
command. Retrieve the JSON file, then run the second command in a fresh
process on another installation of the same build. Replace the sample path
with the retrieved file path.

```sh
python -I -S scripts/replay_water.py --capture wet-gas.json
python -I -S scripts/replay_water.py --verify wet-gas.json --sha256 DIGEST
```

Replace `DIGEST` with `artifact_sha256` from the capture output, obtained
separately from the attachment. This detects changes in transit, including
line endings or reformatting. It does not authenticate the sender. Without
`--sha256`, numerical replay is still possible but `transfer_checked` is
false. Require both a successful rerun and `transfer_checked: true` for
file delivery evidence. The verifier reads at most 64 KiB plus one byte,
rejects ambiguous duplicate JSON fields and checks the digest before
resolving Java. The [sample study](../benchmarks/wet-gas-0.1.11.json)
requires the [matching session version](../benchmarks/README.md). Never use it as proof of a client run.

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
