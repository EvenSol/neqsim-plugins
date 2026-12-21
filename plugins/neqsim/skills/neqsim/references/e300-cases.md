# E300 reservoir fluids in a process

Read this before using an E300 reservoir fluid deck in a process, or moving a process with its decks to another session. Run the commands from the skill directory, where the example files are under `references/`.

## A standalone E300 fluid in another session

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
Use `outTemperature` for a Heater or Cooler in both compact JSON and XML. Older saved
cases using `outletTemperature` remain readable, but new exports use the canonical
NeqSim process-JSON field and supplying both names is rejected as ambiguous.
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

## Durable server project revisions

An operator-enabled MCP server can retain the verified inline definition as immutable
project revisions. Configure an absolute private directory on the server host with
`NEQSIM_MCP_PROJECT_DIRECTORY` and use the same authenticated caller identity in later
sessions. Do not place the directory or a credential in a tool argument.

```sh
python scripts/e300_project.py save train.case.json train.receipt.json --name train --version case-1
python scripts/e300_project.py open train.receipt.json
# After revising the portable case, append with optimistic revision checking.
python scripts/e300_project.py save variant.case.json variant.receipt.json --name train --version case-2 --append train.receipt.json
```

The small receipt contains project/revision IDs and SHA-256 values, never E300 bytes,
working handles, credentials or host paths. A working `modelId` is intentionally recreated
after each server restart. The project remains scoped to the same server storage and caller;
to move between unrelated ChatGPT, Claude or Copilot hosts, transfer the complete portable
`.case.json` file and save it into that host's approved project store. This saves definitions,
not results or dynamic restart state. If project storage is unavailable, keep using explicit
portable export/import rather than weakening server policy.

## Exchange native NeqSim process JSON

Use `save` with an existing canonical E300 runProcess definition or use the
[example](e300-native.json). Supply each deck explicitly. The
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
Canonical Heater and Cooler properties use `outTemperature`. The legacy
`outletTemperature` alias is accepted and normalized during import.
Stop if the definition cannot be preserved. Never drop a rejected setting.
