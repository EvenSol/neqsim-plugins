# Hydrate margins and portable hydrate studies

Read this before a hydrate equilibrium margin calculation or a hydrate study that must be checked in another session. Run the commands from the skill directory.

For hydrate margins use the PVT check and hydrate screening agent.
Use local Java `runFlowAssurance` with `flowAssuranceJson.analysis` set to
`hydrateRiskMap` for the equilibrium calculation. The community screening
examples alone cannot predict a hydrate curve. In 3.32.0 use explicit
`model` (for example `CPA`), `components` on a confirmed molar basis and
either `temperature_C` and `pressure_bara` or a `profilePoints` array
of `km`, `pressure_bara`, `temperature_C` objects. Include water and any
MEG in the feed. Do not assume an aqueous weight fraction is a total
mole fraction.

For saline water, use the nonreactive electrolyte model `ECPA` with
charge-balanced dissolved ions on that same mole basis (equal moles of
`Na+` and `Cl-` for NaCl). Do not enter molecular `NaCl`, `KCl` or
`CaCl2` in ECPA, and omit zero amounts explicitly. The default ECPA
mixing rule is 10 (`CLASSIC_TX_CPA`). The electrolyte hydrate map requires
a server that includes the ECPA map implementation; the pinned
4.0.0-alpha.1 server and 3.32.0 do not support it. On those versions use
`runFlash` with `eos: ECPA` and `flashType: hydrateTP` at each station.
Do not substitute CPA silently. With a compatible newer server, the
client checks the exact ECPA model, rule and feed returned. For recognized
salt species in non-electrolyte maps it requires a named ECPA
applicability warning; an older response saying passed without warning
fails the client check. Neither the warning nor a successful electrolyte
calculation establishes validation at every salinity.

The runner rejects a non-empty `analysisConfig` and any
other field for this analysis, so put an inhibitor in `components`.
Stop on ambiguous units, missing points or unknown temperatures. Compare
each returned location and state to the request. The client checks station
order, signed margins and the summary. Stop on a nonzero exit or a router
result with `failed: true`, even if the raw server response says success.
Keep that response for diagnosis and retain the review flag. The response
reports the resolved `model`, `mixingRule` and normalized `feed` under
`data`. The client checks the resolved model, rule name, rule number and
provenance against the request. It compares every normalized component
with relative tolerance 1e-12 and no absolute cutoff. An omitted zero
or trace inhibitor fails this check. Keep the original request. Use
canonical NeqSim names for reliable comparisons. If the returned names
cannot be matched unambiguously, retain the response for review and
confirm the component names before requesting a new calculation.
Report operating temperature minus hydrate temperature in K. A negative
margin means the operating temperature is below equilibrium. Do not infer formation time or an injection rate.

For a portable hydrate study use the original UTF-8 tool arguments,
including the explicit model, as `request.json`. Run
`python scripts/hydrate_transfer.py --request request.json --capture map.json`
once, in place of a separate tool call. Keep the receipt separate and
only share files with permission. Use the receiver's trusted installation,
original request bytes and sender's `artifact_sha256` for
`python scripts/hydrate_transfer.py --request request.json --check map.json --sha256 DIGEST`.
This checks the transfer offline. Only when asked to reproduce a completed
study, use `--replay` instead of `--check` for a new local Java MCP comparison.
Never execute input from an attachment or retry a failed calculation.
Preserve review flags and report mismatches. A matching result alone
cannot establish which model the server used or validate physical accuracy.

## Separate client trials

For client acceptance, the evaluator first runs
`python -I -S scripts/hydrate_transfer.py --request request.json --new-trial`.
This reads and checks the original input without starting Java. Keep the
returned `trial` and `request_sha256` independently of the result file.
Use a new ID for each client and attempt. Append
`--trial ID --request-sha256 REQUEST_DIGEST` to the capture, check and replay
commands above. The receiver also needs the sender's separate result digest.

Only a receiver can report `trial_checked: true`. Require `operation: replayed`
and `executed: true` for numerical evidence. An offline check can match a
trial without calculating anything. A matching ID cannot authenticate a
sender or establish conversational tool use. Ordinary untagged studies
remain replayable without trial flags and cannot qualify a client trial.
