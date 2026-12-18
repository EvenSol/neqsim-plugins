# Does Step 0 routing help? A live comparison

`test_routing_prompts.py` checks only that the router picks the expected workflows. It says nothing about whether sessions follow Step 0 or whether results improve. This protocol measures that. Nothing here has been run yet.

## Design

- **Arms:** `base` (plugin at the commit before the routing change) and `routing` (this branch). Same model, same host, same MCP runner (NeqSim 3.32.0), fresh session per run, no shared memory.
- **Prompts:** `fixtures/routing_prompts.json`, `study` and `exempt`. Run each prompt at least 3 times per arm (model output varies), in random order. Do not tell the session which arm it is in.
- **Prompt wording:** use the prompt text as given. Do not mention agents, skills or routing.
- **Decide before running:** the success criteria below and the number of repeats. Do not change them after seeing results.

## What to record per run (`meta.json`, see `score_routing_runs.py`)

| Field | How |
| --- | --- |
| `seconds`, `tokens` | from the host's run log, whole session |
| `rework` | count of calculations or fits thrown away and redone (decided by a reviewer reading the transcript) |
| `correct` | blinded verdict against a reference (known value or a checklist written before the run); `null` if not judged |
| receipt | `workflow_receipt.json` from the working directory, `routing` arm only |

## Metrics

1. **Read coverage:** share of `study` runs whose receipt shows every `expect` workflow read. `base` has no receipt, so judge it from the transcript with the same rule.
2. **Over-routing:** share of `exempt` runs that ran `route.py` or read workflows.
3. **Rework per run** and **correct share**.
4. **Median seconds and tokens**, reported separately for `study` and `exempt`.

## Reading the result

- Routing is useful if read coverage rises clearly and rework or wrong results fall. A rise in time on `study` prompts is expected and is the price; report it.
- Over-routing above a few percent on `exempt` prompts means the skip rule in Step 0 needs tightening.
- With about 3 repeats of 14 prompts per arm the sample is small. Report counts, not only percentages, and do not claim a difference from a handful of runs.
- `known_gap` prompts test routing quality, not the routing step. Keep them out of the headline numbers.

Run: `python tests/score_routing_runs.py RUNS_DIR`.
