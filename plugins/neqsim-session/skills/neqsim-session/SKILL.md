---
name: neqsim-session
description: Run NeqSim thermodynamic and process calculations in the current session and find the appropriate core or community NeqSim agent or skill. Use for phase equilibrium, PVT, fluid properties, process flowsheets and NeqSim engineering workflows.
---

# Run NeqSim in the session

Use a connected NeqSim MCP server first. If the client has no connection and the conversation has an executor, start the official Java MCP server **inside the session**. Use the dependency-free Python 3.10+ CLI first; no pip installation or MCP Python SDK is needed. Java 21+ and a verified release JAR or a trusted existing runtime are required. From the skill directory:

```sh
python scripts/mcp_stdio.py --doctor
python scripts/mcp_stdio.py --list
python scripts/mcp_stdio.py --describe runProcess
python scripts/mcp_stdio.py --describe runFlash
python scripts/mcp_stdio.py --call runFlash < references/methane-water.json
```

The diagnostic is offline and checks runtime candidates. The CLI searches `NEQSIM_MCP_JAR` (explicit trusted override), the cache (`NEQSIM_MCP_CACHE`, default `~/.cache/neqsim-session`), and the skill's `runtime` directory. If no verified runner exists, it downloads the pinned NeqSim 3.31.0 release JAR, checks its SHA-256, and caches it. Do not claim a runner is present just because the plugin is installed. If downloads are blocked, report the missing runtime rather than retrying repeatedly or inventing results. The CLI supports tool discovery, schema inspection, JSON arguments, protocol negotiation, timeouts, and engineering failure detection. For multiple calls in a study, reuse `StdioSession` with the same command and environment used in `main`.

The existing official Python SDK route is retained: with `mcp==1.29.0` already available, use `python scripts/mcp_session.py --list`, `--describe runFlash`, or `--call runFlash < references/methane-water.json`. Its `open_session` async context manager keeps one server alive for a study. Inspect the advertised input schema before selecting any tool. Check both the MCP response and the engineering status and warnings in the returned payload.

## Integrated process engineering

For process models, discover the actual process, reporting, sizing and costing tools and inspect their schemas; do not assume tool names or fields beyond those advertised. Construct a connected flowsheet with stream units, EOS, pressure levels, separator phases, equipment and explicit recycle tear streams. For separation/recompression with power generation, connect condensate and fuel gas returns, split fuel from export gas, include fuel conditioning and match turbine-generator load to compressor motors and auxiliaries. Verify all recycle convergence, component and energy balances, electrical capacity, and product flow. Report equipment dimensions, weights, costs and plot area only if supported by calculated sizing results; clearly distinguish user assumptions, preliminary estimates, and verified outputs. If a required feature is not covered by the MCP schema, use the direct Java API for that part and label the execution route.

Use a tool when it covers the requested calculation **and** the required model, inputs and outputs. For a custom calculation, unsupported model setting or a result the tool does not expose, call the NeqSim Java API directly, from Python through JPype or from Java. If the server cannot start, report the cause and use the direct route when available. Respect deployment restrictions and report failed calculations explicitly.

For the direct route, install `neqsim==3.31.0` in the session environment if network access permits. The Python wheel supplies the Java library. A fresh Python process starts the JVM on importing `from neqsim import jneqsim`. Use `scripts/flash.py` as an executable example. It uses the same feed and conditions as the MCP example and also checks component balances. For example, to obtain component fugacity coefficients beyond the fields returned by the pinned MCP flash tool, use the direct script's per-phase `fugacity_coefficients`. Construct the user's actual fluid and model separately and reuse one JVM within a study or sweep. When no execution route is available, label any generated example as unexecuted.

## Use the public NeqSim workflows

Search `references/catalog.tsv` for the relevant agent or skill. It contains both core and community entries. With Python, run `python scripts/catalog.py pvt` from this skill directory to print immutable source links. The `--kind agent` and `--kind skill` filters narrow the search. Without Python, use the relative path from the index and the corresponding repository revision in `references/sources.json` to read the file on GitHub.

Open the selected workflow and its required skills. Use local pinned checkouts, the full public packs, or GitHub access in the session. Resolve relative links and supporting package files against the original source directory. Community agents may distinguish required skills from optional context skills. For a composition/PVT task, start with `pvt-agent` and its required `neqsim-fluid-quality-check` skill. For code-bearing skills, use the package and documented entry point at the same revision.

Report the actual engine version, model, input basis, units and numerical results. Preserve model warnings and distinguish component-balance checks from validation against measured data.
