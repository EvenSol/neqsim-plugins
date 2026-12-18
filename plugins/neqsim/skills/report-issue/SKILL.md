---
name: report-issue
description: Draft a NeqSim bug report or suggestion and give the user a link that opens it on GitHub for them to submit. Use when the user wants to report a problem, request a feature or give feedback on NeqSim, its MCP tools, a NeqSim agent or skill, or this plugin, or asks you to report a NeqSim limitation that blocked their task.
---

# Report a NeqSim bug or suggestion

You prepare the report. The user sends it. Never file an issue yourself unless the user asks you to in this conversation and the session has their GitHub access.

## 1. Decide where it belongs

| The problem or idea is about | Target | Repository |
| --- | --- | --- |
| A calculation, a model, equipment, an MCP tool, the report tool | `neqsim` | `equinor/neqsim` |
| Installing the plugin, starting NeqSim in the session, the plugin's own guidance, manual or scripts | `plugin` | `equinor/neqsim-plugins` |
| A published community agent | `agents` | `equinor/neqsim-community-agents` |
| A published community skill | `skills` | `equinor/neqsim-community-skills` |

If you cannot tell, ask the user one question. For a suspected NeqSim bug, first check that it is not already listed under "Known limits" in the user manual or in the release notes, and say so if it is.

## 2. Protect the user's data

- Do not put the user's compositions, well, field or asset names, project figures, file paths or file contents in the report.
- Reproduce the problem with a public or invented case, for example the methane and water example in `../neqsim/references/methane-water.json` or a small made-up gas. Say in the report that the case is invented.
- If the problem only shows with the user's own data, ask before you include any of it and include the smallest part that shows it.
- Do not paste secrets, tokens or environment variables.

## 3. Collect the facts

For a bug: what happened, what was expected, the smallest steps that show it, the exact error text, and whether the MCP tool or the Python route was used. For a suggestion: what is wanted and why it would help. Rerun the failing step once if that is cheap, so the report describes what happens now.

## 4. Make the draft

From this skill's folder run the helper in the `neqsim` skill next to it. It adds the versions (plugin, NeqSim, Java, Python, operating system) and sends nothing.

```sh
python ../neqsim/scripts/report_issue.py --kind bug --target neqsim \
  --title "Short, specific title" \
  --description "What happened." \
  --expected "What you expected." \
  --steps "Steps with a public or invented case." \
  --client "The client and version, if known"
```

Use `--kind suggestion` for an idea. For long text use `--description-file` and `--steps-file`, and `--output report.md` to keep the draft as a file. The result is JSON with `body` (the report), `url` (a GitHub link with the report filled in) and `url_holds_full_report`.

## 5. Hand it to the user

1. Show the title and the full report text.
2. Give the link. Say that it opens a new issue on GitHub with the text filled in, that they need a GitHub account, and that nothing is sent until they press submit.
3. If `url_holds_full_report` is false, the text was too long for a link. Give the draft as a file or in the chat and ask them to paste it.
4. Ask them to read the last line of the report, which confirms that it holds no confidential data.

If the helper cannot run, write the same sections by hand (what happened, what I expected, steps to reproduce, environment) and give the link `https://github.com/OWNER/REPO/issues/new` for the repository from step 1.
