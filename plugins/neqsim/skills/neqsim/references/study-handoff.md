# Study handoff

## Lab intake

GitHub raw content and package indexes often work, but use only permitted
hosts. If access is denied, stop fetching there. Request a PDF upload or
approved access. Keep the original file local, record its digest and extract
the table page by page. Compare OCR with the page image, including decimal
separators, trace symbols, footnotes and the headings over each column.
Record source URL, licence or unknown reuse status, report, page, date and
bottle. Check each mole column sums to 100 within its rounding tolerance,
units, gas versus liquid, dry basis, recombination, reservoir temperature,
absolute pressure, separator conditions and consistency across bottles.
Resolve discrepancies before tuning. Never silently combine bottles.

## Long studies

Use a host job runner if available. The following POSIX example assumes an
approved local folder, a prepared study.py using the upstream Java APIs and
a script that returns nonzero on failure and writes a complete JSON result.
Use a fresh run folder so an old result cannot be mistaken for completion.

```sh
python -m venv .venv
.venv/bin/python -m pip install neqsim==3.31.0 matplotlib
mkdir run-01 || exit 1
( .venv/bin/python study.py --seed 17 --out run-01/result.tmp &&
  mv run-01/result.tmp run-01/result.json ) >run-01/run.log 2>&1 &
job=$!
wait "$job" && test -s run-01/result.json
```

Start JPype once per worker process via from neqsim import jneqsim. Keep
each JVM alive across evaluations. Check the job status, log, result schema
and convergence. Use the host's file notifications or job monitor if the
shell cannot stay open. Save seeds, case inputs, units, solver settings,
versions and rejected cases. Save Matplotlib figures as SVG and PNG with a
noninteractive backend. Provide Plotly HTML offline and a static export
where supported. A local browser preview can capture the figure when
approved. Do not send the study to an online renderer.

## Export and replay

The original report, full composition, E300, model, results and plots can
all be sensitive. Obtain destination and classification approval before
copying anything. Keep a relative-path manifest in the same access boundary.
Use an immutable workflow commit and actual engine version. Example fields:

```json
{"classification":"project-restricted","neqsim":"3.31.0",
 "workflowCommit":"replace-with-resolved-commit","inputs":{"seed":17},
 "assumptions":["C6-C9 densities estimated"],
 "files":[{"path":"case.e300","sha256":"replace-with-computed-digest"}]}
```

List each deliverable including JSON, plots, assumptions and report. Compute
each digest with sha256sum or Python hashlib.sha256(path.read_bytes()).hexdigest().
Copy only approved files to the agreed project folder, restricted Drive
location or authorized private repository. Record the resulting file IDs
and manifest digest separately. Never commit a private deck to a public
repository. On reload check that all paths stay within the chosen directory,
verify the trusted manifest hash and every file hash, stop on mismatches,
then rerun the saved case with the recorded engine and compare balances.
