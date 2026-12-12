---
name: neqsim-session
description: Run NeqSim thermodynamic and process calculations in the current session and find the appropriate core or community NeqSim agent or skill. Use for phase equilibrium, PVT, fluid properties, process flowsheets and NeqSim engineering workflows.
---

# Run NeqSim in the session

Use a connected NeqSim MCP server first. If the client has no connection and the conversation has an executor, start the official Java MCP server **inside the session**. With Java 21 and Python 3.12 available, install `mcp==1.29.0` in a session virtual environment. From the skill directory:

```sh
python scripts/mcp_session.py --list
python scripts/mcp_session.py --describe runFlash
python scripts/mcp_session.py --call runFlash < references/methane-water.json
```

The helper downloads the pinned NeqSim 3.31.0 release JAR, verifies its SHA-256 and caches it. Set `NEQSIM_MCP_JAR` to use an existing trusted runner JAR. Each command starts the Java server over stdio and closes it on exit. For a study, import `open_session` from the script and reuse one `async with open_session() as session` block for all discovery and calls. Inspect the advertised input schema before selecting a tool. Check both the MCP response and the engineering status and warnings in the returned payload.

Use a tool when it covers the requested calculation **and** the required model, inputs and outputs. For a custom calculation, unsupported model setting or a result the tool does not expose, call the NeqSim Java API directly, from Python through JPype or from Java. If the server cannot start, report the cause and use the direct route when available. Respect deployment restrictions and report failed calculations explicitly.

For the direct route, install `neqsim==3.31.0` in the session environment. The Python wheel supplies the Java library. A fresh Python process starts the JVM on importing `from neqsim import jneqsim`. Use `scripts/flash.py` as an executable example. It uses the same feed and conditions as the MCP example and also checks component balances. For example, to obtain component fugacity coefficients beyond the fields returned by the pinned MCP flash tool, use the direct script’s per-phase `fugacity_coefficients`. Construct the user's actual fluid and model separately and reuse one JVM within a study or sweep. When no execution route is available, label any generated example as unexecuted.

## Use the public NeqSim workflows

Search `references/catalog.tsv` for the relevant agent or skill. It contains both core and community entries. With Python, run `python scripts/catalog.py pvt` from this skill directory to print immutable source links. The `--kind agent` and `--kind skill` filters narrow the search. Use quoted terms in any order, e.g. `python scripts/catalog.py "separator train" --kind skill`. The same ID can occur in multiple repositories. Compare their inputs and dependencies and select by pinned path. Use `--source core` or `--source community` to narrow the results. Without Python, use the relative path from the index and the corresponding repository revision in `references/sources.json` to read the file on GitHub.

Open the selected workflow and its required skills. Use local pinned checkouts, the full public packs, or GitHub access in the session. Resolve relative links and supporting package files against the original source directory. Community agents may distinguish required skills from optional context skills. For a composition/PVT task, start with `pvt-agent` and its required `neqsim-fluid-quality-check` skill. For code-bearing skills, use the package and documented entry point at the same revision.

Report the actual engine version, model, input basis, units and numerical results. Preserve model warnings and distinguish component-balance checks from validation against measured data.

## Adapt the same calculation to the audience

For teaching, search for the subject and separately for `notebook` if a lab is useful. State a learning objective, invite a prediction, explain the governing balance and show one reproducible parameter change. Explain why the result changes. Keep exercises separate from worked answers.

For engineering, state the decision, input basis and assumptions. Check convergence and relevant material and energy balances, including recycles. Show residuals with units or normalization and the acceptance criteria. Mark unavailable checks explicitly. Include a sensitivity to a decision-driving input and identify what requires independent validation before design use. Provide the rerun inputs and pinned workflow links.

For the public wet-gas exercise, read `references/water-lab.md` first. Run
`python scripts/water_lab.py worked` in a writable directory using the script's
resolved path and a new output directory. Share the generated files as requested.

Use `python scripts/catalog.py "characterization composition" --kind agent --details`
in the extracted package to search workflow descriptions as well as IDs.
Read the JSON lines for pinned paths, required skills and optional context.
Resolve every required skill before execution. A match is a candidate, not
evidence of execution or permission.
