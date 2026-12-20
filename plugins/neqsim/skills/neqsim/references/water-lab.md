# Where does the water go?

Use a phase balance to explain how much water remains in wet methane.
Start with one mole of feed containing 0.90 mol methane and 0.10 mol water
at 40 bara. Use NeqSim SRK-CPA (Statoil), mixing rule 10, with multiphase
checking.

1. Before looking at the results, sketch how gas water content might
   change from 20 to 25 to 30 °C. Explain your prediction.
2. Use the supplied results or run the lab below. In `results.json`,
   find the gas and aqueous phases by name. Each phase amount is a
   fraction of feed. Each composition is a fraction of that phase.
3. At 20 °C, multiply each phase amount by its water mole fraction,
   then add the contributions. Do you recover 0.10 mol to within
   1e-8 mol using unrounded values? Explain why the gas contains
   less than 10 mol% water.
4. Convert the three gas water mole fractions to wet molar ppm.
   Calculate the mean change per kelvin from 20 to 30 °C. Compare
   `water.svg` with your prediction.
5. At 25 °C, what percentage of **inlet methane** dissolves in water?
   What independent measurement would test the gas water prediction?

Ask for the separate `solution.md` after completing the balances.

## Run or replay with a local Java runner

From the extracted session skill, choose a new writable output folder.
The standard run needs Java and the pinned MCP runner. Python site
packages are unnecessary. Use the resolved script path if working elsewhere.

```sh
python -I -S scripts/water_lab.py worked
python -I -S scripts/replay_water.py --verify worked/case.json --sha256 DIGEST
```

Replace `DIGEST` with the original `artifact_sha256` printed at capture.
Keep that receipt separate from the transferred file. Compare the receiver's
results and digest with the sender's record. A matching replay tests
reproducibility. It does not establish agreement with measurements.

For a client trial, first run `python -I -S scripts/replay_water.py --new-trial`.
Pass the issued ID as `--trial ID` to both commands. Only when offline with
no cached runner and local fallback permitted, the sender can explicitly use
`python scripts/water_lab.py worked --trial ID --allow-offline-jpype`
with the pinned wheel and JPype. If the receipt says `local-jpype`, add
`--from-jpype` to verification. The receiver still requires local Java MCP.

Managed sessions require the approved local runner even if
`--allow-offline-jpype` is supplied. If the runner is missing, keep
the trial unexecuted. Do not issue a solution or change the deployment
settings. See [managed sessions](wet-gas-exercise.md#managed-sessions).
