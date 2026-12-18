---
name: help
description: Show how to use the NeqSim plugin, where its user manual is and whether NeqSim can run in this session. Use when the user asks for NeqSim help, the manual, how to get started, what the plugin can do, or how to do a task with it such as creating a fluid, building or saving a process, a dynamic run or a report.
---

# NeqSim help

Answer in the user's language. Keep the first reply short. Do not paste the whole manual.

## When the user asks for help in general

Reply with these four parts:

1. **What it does**, in one sentence: the plugin runs NeqSim calculations inside this session and reports the numbers with their checks.
2. **Things to try**, as a short list of prompts the user can copy:
   - "Check whether NeqSim can run here."
   - "Flash 90 mol% methane and 10 mol% water at 20 °C and 40 bara with CPA."
   - "Build a two-stage separation ..." (offer the full example from chapter 5 of the manual)
   - "Save this process as a file I can keep."
   - "Make a process study report for this model."
   - "Report this as a NeqSim bug."
3. **The manual.** Say that the user manual ships with the plugin and give both ways to open it:
   - the file `USER_MANUAL.md` in the plugin folder (`${CLAUDE_PLUGIN_ROOT}/USER_MANUAL.md` in Claude Code, otherwise two folders above this file),
   - online at https://github.com/equinor/neqsim-plugins/blob/main/plugins/neqsim/USER_MANUAL.md
4. **An offer**: to check that NeqSim can run here, to open a chapter of the manual, or to start on the user's task.

## When the user asks how to do something

Read the matching chapter of `USER_MANUAL.md` and answer from it. Give the example prompt from that chapter and offer to run it. The chapters are: 1 how it works and the MCP-first order, 2 getting started, 3 creating a fluid, 4 fluid calculations, 5 building a process at steady state, 6 changes and sweeps, 7 dynamic simulation, 8 reports and flow diagrams, 9 saving and opening a process, 10 finding a workflow, 11 what to check, 12 problems, 13 reporting a bug or suggestion, 14 limits.

If the host can show a file or a link, show the manual itself. If it cannot, quote only the part that answers the question.

## When the user asks whether NeqSim can run

Run `python ../neqsim/scripts/mcp_stdio.py --doctor` from this skill's folder (the script is in the `neqsim` skill next to this one). Report in plain words what is ready and what is missing, using its `next_steps`. Do not show the raw JSON unless asked. If the check cannot be run, say that you could not check.

## Then

For the calculation itself, use the `neqsim` skill of this plugin. For a bug report or suggestion, use the `report-issue` skill.
