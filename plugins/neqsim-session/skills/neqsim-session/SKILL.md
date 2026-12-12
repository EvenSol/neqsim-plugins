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

Search `references/catalog.tsv` for the relevant agent or skill. It contains both core and community entries. With Python, run `python scripts/catalog.py pvt` from this skill directory to print immutable source links. The `--kind agent` and `--kind skill` filters narrow the search. Without Python, use the relative path from the index and the corresponding repository revision in `references/sources.json` to read the file on GitHub.

Open the selected workflow and its required skills. Use local pinned checkouts, the full public packs, or GitHub access in the session. Resolve relative links and supporting package files against the original source directory. Community agents may distinguish required skills from optional context skills. For a composition/PVT task, start with `pvt-agent` and its required `neqsim-fluid-quality-check` skill. For code-bearing skills, use the package and documented entry point at the same revision.

Report the actual engine version, model, input basis, units and numerical results. Preserve model warnings and distinguish component-balance checks from validation against measured data.

## Keep an engineering history for iterative studies

When a study runs more than a few model trials (an optimisation, a tie-in screening, a design search), record every trial with `scripts/study_history.py`. For the optimisation loop itself, follow the core `neqsim-agentic-process-optimization` skill. For a task that continues after its first report, use the core `neqsim-continuous-task-improvement` ledger. This history covers the iterations inside one study.

```python
import study_history as history
trial = history.record_trial("history.jsonl", hypothesis="...", decisions=decisions, parent="T-003",
                             status=status, results=results, utilisation=utilisation,
                             engine={"neqsim": "3.31.0"}, model_sha256=history.file_sha256("model.py"))
history.record_decision("history.jsonl", trials=[trial["id"]], verdict="adopt", rationale="...")
```

- Write the hypothesis before the run and the decision (`adopt`, `reject`, `verify` or `park`) after it.
- Give a trial the status `unknown` when a solver did not converge or a unit failed. An unknown trial is never evidence about the design and never the best design.
- Score every trial on the whole facility. A change that improves one unit can break a limit elsewhere.
- Re-run the leading designs at a higher model fidelity before recommending one, and record those runs in the same history.
- Never edit earlier lines. Correct a mistake with a new decision event. `python scripts/study_history.py check history.jsonl` detects changed or removed lines, and `render` writes a Markdown view.
