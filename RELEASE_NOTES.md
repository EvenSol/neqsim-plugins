# NeqSim plugin 0.1.15

This release moves the Java MCP runner, the Python wheel pin and the three public source revisions to NeqSim 3.32.0 and refreshes the workflow catalog.

## Changes

- Run NeqSim 3.32.0. The runner checksum and the source revisions are in `scripts/mcp_session.py` and `references/sources.json`. The direct Python route expects `neqsim==3.32.0`, whose Java library is the `neqsim-3.32.0.jar` release asset.
- Find two more agents (`well-sand-erosion`, `labyrinth-seal-study-agent`) and three more skills (`neqsim-well-sand-erosion`, `neqsim-labyrinth-seal-study`, `neqsim-desktop-dialog-guard`) in the pinned catalog. The community revisions are `22c0735c` (agents) and `d3b5a597` (skills).
- Use three more MCP tools listed by the 3.32.0 runner: `characterizeFluid`, `checkProductSpecs` and `runOptimization`. Read each schema first. Only `characterizeFluid` was run here, once.
- Plan a Whitson gamma characterization. The 3.32.0 PVT toolkit runs it, so the plan no longer reports the method as unsupported. It asks for `gamma_alpha` and `gamma_eta_g_mol`.
- Read the [process guide](docs/process-models.md) for what 3.32.0 fixed: the valve pressure check in `runProcess` and in the process report, `manageSession` on a process definition, the Mermaid flowsheet, warnings for unsupported compressor map keys, generated screening compressor maps, compact `runProcess` replies with `includeStreamSummary`, and colour, larger sheets and one-sheet drawings in the process report.
- Run `scripts/e300_case.py run --inline-e300` with the pinned runner. The default stays path-based.
- Name a plus fraction `C10+` or `C7+` with the Pedersen model. Earlier releases needed `C10`.
- Read [SURF studies](docs/surf-studies.md) for the 3.32.0 toolkit: gas injection is now refused by the specification check, and drawings and the report follow the supplied layout.
- See what a host is missing with `python scripts/mcp_stdio.py --doctor`. It reports the Java version, the cached runner, the installed wheel and a `next_steps` list. A command that cannot start for lack of Java, the runner or the wheel now prints one line that names the missing part, where it used to print a Python traceback. The MCP route needs only Python 3.10+ and Java 21+, with no Python packages.
- Load a shorter skill. Hydrate studies, batch sweeps, the public wet-gas exercise, E300 cases and compressor curves moved unchanged from `SKILL.md` to files under `references/`, which the skill names per task. `SKILL.md` went from 33 KB to 18 KB.
- Start the Java server without its banner, so each call adds less noise to the session.
- Read a plugin page written for a new user: what to ask, what you get, what you need and what has been tried in each client. Its detailed command examples moved unchanged to the [command-line reference](docs/command-line.md).
- Read the illustrated [user manual](plugins/neqsim/USER_MANUAL.md), shipped with the plugin: creating fluids, fluid calculations, building a process, steady-state and dynamic runs, reports and flow diagrams, saving and opening a process, how the MCP server is used before Python or Java, what to check and what to do when something goes wrong. Its numbers and figures come from runs on NeqSim 3.32.0.
- Open the help with `/neqsim:help` in Claude Code, or "NeqSim help" in any client. It is a second skill of the plugin and points to the manual.
- Report a bug or suggestion from the chat with `/neqsim:report-issue`. The assistant drafts the report with the versions in use and gives a GitHub link with the text filled in. The user submits it. Nothing is sent by the plugin, and the draft holds versions only, with no paths or user data. This repository gains issue templates with the same headings.
- Start from a ready-made process with the new [process library](plugins/neqsim/skills/neqsim/library/README.md): six steady cases (oil, lean and rich gas, wet gas on CPA, a closed-loop TEG dehydration plant, NeqSim's 22-unit example) and one dynamic demonstration, each with a draw.io drawing from NeqSim's `DrawioPfdExporter`. NeqSim's own layout check is stored with each drawing, and an independent review against the upstream `pfd-layout-review` rules returned the TEG and 22-unit drawings with defects the exporter cannot yet fix; they are listed per case. `scripts/library.py` lists, shows, runs (with `--set` edits), saves and adds cases, and remakes the drawing from the current JSON each time. User cases stay in a private folder, are confidential by default and are shared by pull request. Two experimental dynamic cases that do not hold in 3.32.0 are included with their findings, and `run` adds a temporary trend check because `runDynamic` can report `passed` for pressures that are not physical.
- Show a process in the chat. `scripts/library.py show`, `run`, `save` and `add` now also write a PNG and SVG of the process flow sheet, made by NeqSim's `process-report` through the new `scripts/pfd_preview.py` (pinned `devtools`, fetched once), and the skill tells the assistant to show it without a second request. A chat cannot render the `.drawio` file, which is still written. `NEQSIM_PREVIEW=0` turns it off.
- Give tool arguments with `--input FILE` in `local_first.py`, `mcp_stdio.py` and `mcp_session.py`, for PowerShell and other shells without `<`. Empty input now says what to send.

## Still open in 3.32.0

- `useCompressorChart: true` with no map fails with only "Failed to run unit operation".
- A `runProcess` reply for about 20 units is still trimmed. Check `truncation`.
- Gas injection and gas lift lines cannot be studied with the `surf-study` toolkit.
- `runDynamic` can report `passed` for a result that is not physical. Read the trends ([NeqSim-Colab #530](https://github.com/EvenSol/NeqSim-Colab/issues/530)).
- The JSON builder does not wire `SimpleTEGAbsorber` (no gas-out or liquid-out), so the TEG library case uses a trayed column as contactor ([#528](https://github.com/EvenSol/NeqSim-Colab/issues/528)).
- A JSON `DistillationColumn` reads `reboilerTemperature` and `condenserTemperature` as kelvin whatever unit is given, and the gate still passes. Give kelvin ([#529](https://github.com/EvenSol/NeqSim-Colab/issues/529)).
- `DrawioPfdExporter` leaves blocking layout defects on a TEG loop and a gas/liquid boundary swap on the 22-unit case ([#531](https://github.com/EvenSol/NeqSim-Colab/issues/531)).

## Upgrade

Replace the session plugin with `neqsim.zip`, or update both `neqsim` and `neqsim-community` from `neqsim-public-packs.zip`. The standalone `neqsim-gas-water-study.zip` includes both archives. Install `neqsim==3.32.0` for the direct Python route. Keep older replay files with their original plugin and source revisions. Changing the version in a saved file invalidates its checksum. The public wet-gas case, the two-stage separation example and the gas network example gave the same numbers on 3.31.0 and 3.32.0.
