# Compressor curves in process JSON (NeqSim 3.32.0)

Read this before putting a compressor performance map in a `runProcess` definition.

Put a compressor's performance map in the process JSON of `runProcess`, in the compressor's `properties.compressorChart`, so the model stays replayable. Do not build it only in Python. The key names below are the tested form for a measured map (checked on 3.32.0 with a two-speed map and on 3.31.0 with a seven-speed map), with one row per speed line; the numbers are only a shape example:

```json
"compressorChart": {
  "chartType": "interpolate and extrapolate", "headUnit": "kJ/kg",
  "speeds": [8550, 9500], "flows": [[7000, 9958, 11452], [7745, 11065, 15491]],
  "heads": [[91.3, 83.0, 74.7], [112.8, 102.5, 71.8]],
  "polytropicEfficiencies": [[69, 78, 74], [69, 78, 66]],
  "surgeCurve": {"active": true, "flow": [7000, 7745], "head": [91.3, 112.8]},
  "stoneWallCurve": {"active": true, "flow": [11452, 15491], "head": [74.7, 71.8]},
  "useCompressorChart": true
}
```

Use actual inlet flow in m3/h, head in kJ/kg and efficiency in percent (the 3.32.0 test returned 0.789 next to a 78 point). The returned `processDefinition` writes the same keys back, so it can be stored and replayed. In 3.32.0:

- An unsupported `compressorChart` key such as `speedCurves` or `curves` is ignored, and the reply now carries a warning that names it ("Unsupported property 'compressorChart.speedCurves' on K1 was ignored"). Read `warnings` and compare the returned discharge pressure and efficiency with what the map should give.
- `useCompressorChart: true` without a map still fails with only "Failed to run unit operation". Supply a map, or leave the flag out.
- For an early screening study the server can make the map. Use `"compressorChart": {"generate": {"ratedSpeed": 9000, "designPoint": "operating", "numberOfSpeeds": 7, "option": "normal curves"}}` together with `outletPressure`, `polytropicEfficiency` and `solveSpeed: true`, or `"compressorChart": {"template": "PIPELINE"}` with a `speed`. Both ran here, returned the warning "Generated a screening compressor chart" and wrote explicit curves into `processDefinition`. A request that mixed `generate` with `template` or with `useCompressorChart` was rejected with `INVALID_COMPRESSOR_CHART`. The template run changed the achieved duty (60.2 bara and 0.84 efficiency against the requested 60 bara and 0.80). A generated map is no vendor curve: keep it labelled and replace it before any surge or capacity conclusion. See "Compressor maps in single-process JSON" in `docs/process/json_process_models_and_systems.md` at the pinned NeqSim revision.
- The `getCompressorChartAsJson()` report (`speedCurves`, `flow_m3h`, `head_kJkg`) is not the process JSON format. Convert it to `speeds`, `flows`, `heads` and `polytropicEfficiencies`.
- In Java, `generateCompressorChartFromDesignPoint(speed, flowM3h, headKJkg, efficiencyFraction, numberOfSpeeds)` takes the efficiency as a fraction (0.78, not 78). This call was read in the 3.32.0 source and not run.

Before calling a missing feature or an error a NeqSim limitation, check upstream `equinor/neqsim` master (a shallow clone is enough: read the JSON builder and `docs/process/`), because master can be ahead of the pinned 3.32.0. State which of the two you checked, and if master is also wrong or lacks the feature, open an issue and a pull request through the user's fork.
