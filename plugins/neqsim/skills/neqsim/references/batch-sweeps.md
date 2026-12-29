# Native batches and large sweeps

Read this before using the native `runBatch` tool, planning a sweep of many cases or replaying a saved sweep. Run the commands from the skill directory.

For the separate native `runBatch` tool, use one object with base
`components`, `eos`, `flashType` and 1–500 entries in `cases`. In each
case write `"temperature":{"value":25,"unit":"C"}` and
`"pressure":{"value":40,"unit":"bara"}`. Never reuse separate unit
fields from `runFlash`. Use `model` for a per-case EOS override. Supply
the entire composition for a feed override. Retain every row's warnings
and zero-based `caseIndex`. Check exit status, the router's `failed`
flag and the summary. Use top-level `results` and compare its length
with `summary.totalCases` before treating the sweep as complete. Stop on
partial, missing or inconsistent results. A successful calculation count
can include cases whose results were omitted from the reply.

The default 307,200-byte server limit applies to the serialized reply,
so the case count that fits depends on the contents. On older runners,
`data.results` may duplicate `results`, and the server may omit both
copies while reporting `success`. For the reported six-component SRK
sweep, 20 cases fit and 25 lost the entire array. Use the smaller planned
chunks below on the older runner.

On runners containing [NeqSim #6656](https://github.com/equinor/neqsim/pull/6656),
the server keeps one results array. If the batch exceeds the limit, it
keeps the longest ordered prefix that fits. An otherwise successful
batch then reports `partial` with a `warning` quality gate. Inspect
`truncation.omitted` for the original dropped indices or the start and
count of the omitted suffix. Preserve the returned rows and record which
cases were omitted.

For a large new native sweep, plan small groups up front with
`python scripts/mcp_stdio.py --call runBatch --chunk-size 6 --output study.jsonl < cases.json`.
This takes one runBatch object. Choose a new writable file. Inspect
`offset + caseIndex` for each row and preserve all review warnings.
Return the complete file only with permission and provide the receipt
separately. Check a download with the original input and digest using
`python scripts/mcp_stdio.py --verify-chunks study.jsonl --chunk-size 6 --sha256 DIGEST < cases.json`.
This is an offline transfer check. Never automatically split and retry an
already failed or trimmed request.

Only when asked to reproduce a **completed** sweep, use the original
request, chunk size and separate receipt hashes (`artifact_sha256`,
`runner_sha256`) for an explicit local Java MCP replay.
`python scripts/mcp_stdio.py --replay-chunks study.jsonl --chunk-size 6 --sha256 DIGEST --runner-sha256 RUNNER_DIGEST < cases.json`
checks the whole transfer first. Never derive replacement hashes or
execute inputs from the download. Report `replayed` only on full agreement.
Stop at the first error or differing group and retain its offset. Do not
retry or forward data. Exact same-build agreement checks reproducibility
only. Preserve all warnings and qualification limits.
