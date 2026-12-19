<p align="center">
  <img src="./assets/neqsim-logo.png" alt="NeqSim" width="160">
</p>

# NeqSim

Ask for a thermodynamic or process calculation in plain language and get the answer from [NeqSim](https://equinor.github.io/neqsimhome/), the open-source library for fluid properties and process simulation. The plugin starts NeqSim inside your Claude, ChatGPT, Codex or Copilot session, runs the calculation there and reports the numbers together with the checks behind them.

## What you can ask

- "Flash 90 mol% methane and 10 mol% water at 20 °C and 40 bara with SRK-CPA. Report both phase compositions and check the component balances."
- "Build a two-stage separation. Feed: 100,000 kg/hr at 50 °C and 60 bara with 70 mol% methane, 8% ethane, 5% propane, 1.5% i-butane, 2.5% n-butane, 1.5% n-pentane, 2% n-hexane, 7.5% nC10, 1.5% CO2 and 0.5% nitrogen. Use SRK. HP separator, a valve down to 10 bara, then an LP separator. Show the stream table and check the mass and energy balance."
- "Lower the LP valve outlet pressure to 5 bara and show what changed."
- "Show the liquid rate for LP pressures from 3 to 25 bara."
- "What is the hydrate margin for 90 mol% methane and 10 mol% water at 100 bara and 5 °C?"
- "Save this process as a file I can keep, so I can continue in a later session."
- "Make a process study report for this model."
- "Which NeqSim agent and skill should I use for a PVT laboratory report?"

Give temperatures, absolute pressures, flows with units, the composition and the equation of state. If something is missing, the assistant should ask or say which assumption it made.

New here? The [user manual](USER_MANUAL.md) shows, with figures and worked examples, how to create fluids, run fluid calculations, build a process, run it at steady state and dynamically, get reports and flow diagrams, and save and open a process.

| To | In Claude Code | In any client |
| --- | --- | --- |
| Open the help and the manual | `/neqsim:help` | "NeqSim help" |
| Report a bug or suggest an improvement | `/neqsim:report-issue` | "Report this as a NeqSim bug" |

## What you get

- **Results with their basis.** Values with units, the model NeqSim used and any warnings it raised.
- **Checks.** Convergence and, where the calculation supports it, component, mass and energy balances.
- **A process file you keep.** A process model is saved as a small JSON file, so you can change it or pick it up again in a later session.
- **A report when you ask for one.** NeqSim's own report tool writes a process flow drawing, stream and equipment tables, balances and a validation report.
- **A guide to NeqSim's workflows.** The plugin indexes 146 public agents and 323 public skills from NeqSim and its community repositories, each linked at a fixed revision.

## Install

| Client | Command or steps |
| --- | --- |
| Claude | `/plugin marketplace add equinor/neqsim-plugins`, then `/plugin install neqsim@neqsim-plugins` |
| GitHub Copilot CLI | `copilot plugin marketplace add equinor/neqsim-plugins`, then `copilot plugin install neqsim@neqsim-plugins` |
| VS Code (Copilot) | Add `equinor/neqsim-plugins` as a plugin marketplace in the Agent Customizations editor, then install **neqsim** |
| Codex | `codex plugin marketplace add equinor/neqsim-plugins`, then `codex plugin add neqsim@neqsim-plugins` |
| ChatGPT | **Plugins → Add**, then choose the built `neqsim.zip` |

The plugin is listed as **NeqSim** in Claude, Codex and ChatGPT, and as `neqsim` in Copilot and VS Code.

## What you need

- **A session that can run programs.** The plugin has no calculation server of its own. It runs NeqSim where your assistant runs code.
- **Java 21 or newer and Python 3.10 or newer.** Standard calculations need no Python packages.
- **A first download.** The first calculation downloads the NeqSim 3.32.0 runner (about 88 MB) from the NeqSim release on GitHub and checks it against a fixed checksum. Later calculations reuse it. In our test the first flash took 9 seconds including the download and the next one 4 seconds. Your network and machine will differ.

If Java or the runner is missing, the plugin says so in one line and calculates nothing. To see what a session has, ask "Check whether NeqSim can run here", or run `python scripts/mcp_stdio.py --doctor` in the plugin's `skills/neqsim` folder.

| Client | What has been tried with this release |
| --- | --- |
| Claude | Installing with Claude Code, and the calculations behind the examples above, run from the command line in a Claude cloud session. A full conversation has not been checked yet |
| ChatGPT | Not tried. ChatGPT needs an executor that has Java. Without one the plugin explains what is missing |
| VS Code and Copilot CLI | Not tried with this release. On Windows PowerShell, commands take the input file with `--input FILE` |
| Codex | Not tried with this release |

## Your data

The calculation runs inside your session. The plugin never sends a case to a hosted calculation service on its own. The session itself may be a cloud sandbox, so use only data that is approved for it. A saved process file holds the full fluid composition and operating conditions. Keep it in storage you are allowed to use for that data.

## Before you rely on a result

A result is a model prediction from NeqSim 3.32.0. It is not validated against measurements unless you supply them. Check that the solver converged, that the balances close, that the pressures and units are what you meant, and that the chosen model suits the fluid. Treat reports as screening until a person has confirmed the engineering basis.

## Choose the route for a session

The plugin tries the NeqSim MCP server first and uses NeqSim's Python or Java interface only when no tool covers the task. To skip the MCP server for one session, tell the assistant: "Use the native NeqSim API only in this session, no MCP." Say "Use MCP again" to switch back. This is a chat instruction, not a plugin setting, and it ends with the session. See the [user manual](USER_MANUAL.md#turn-the-mcp-server-off-for-a-session).

## Run it yourself

The scripts also run without a chat client. From the plugin's `skills/neqsim` folder:

```sh
python scripts/mcp_stdio.py --doctor
python scripts/local_first.py runFlash < references/methane-water.json
python scripts/mcp_stdio.py --list
```

See the [command-line reference](https://github.com/equinor/neqsim-plugins/blob/main/docs/command-line.md) for sweeps, batches, checks before a run and replaying a saved study.

## More

- [User manual](USER_MANUAL.md): how to use the plugin step by step.
- [Working with process models](https://github.com/equinor/neqsim-plugins/blob/main/docs/process-models.md): which NeqSim tool does what, what was tested and known gaps.
- [Subsea network (SURF) studies](https://github.com/equinor/neqsim-plugins/blob/main/docs/surf-studies.md): what runs in a session and its limits.
- [Running inside a session](https://github.com/equinor/neqsim-plugins/blob/main/docs/local-session.md): requirements, offline use and E300 fluid cases.
- [Release notes](https://github.com/equinor/neqsim-plugins/blob/main/RELEASE_NOTES.md) and [what was checked in each client](https://github.com/equinor/neqsim-plugins/blob/main/docs/client-checks.md).
- [The workflow instructions](skills/neqsim/SKILL.md) the assistant follows.
- Bugs and suggestions: ask the assistant to report it ([manual, chapter 13](USER_MANUAL.md#13-report-a-bug-or-suggest-an-improvement)). It writes the report and gives you a link to submit it. Questions: [NeqSim discussions](https://github.com/equinor/neqsim/discussions).
