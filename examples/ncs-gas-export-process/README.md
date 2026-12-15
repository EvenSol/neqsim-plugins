# NCS rich-gas processing and export chain: screening process (NeqSim 3.31.0)

**Placement (per `CLAUDE.md`):** example case only. The model is a NeqSim process definition (`process.json`) solved by the existing MCP tool `runProcess`. No plugin logic. A reusable gas-export workflow belongs upstream (`gas-export-pipeline-agent`, `process-model`). Where the JSON is stored between sessions is a host decision (Drive, project files or git).

Run (from `plugins/neqsim/skills/neqsim`): `python scripts/mcp_stdio.py --call runProcess` with `{"processJson": <process.json>}` on stdin.

## Flowsheet
wellstream (90 bara, 45 C, 400 t/h) -> HP Sep -> Dewpoint Cooler (5 C) -> Cold Sep -> Export Comp (90 to 180 bara) -> Export Cooler (30 C). HP Sep liquid -> LP Valve (10 bara) -> LP Sep.

## Result (run 2026-12-15, SRK, classic mixing rule)
- Converged, no warnings, auto-validation passed, per-unit mass balance within threshold.
- The feed is single-phase gas at 90 bara and 45 C, so HP Sep makes no liquid and the LP branch carries nothing (LP Sep absent from the report).
- Cold Sep at 5 C and 90 bara: about 63.2 t/h condensate, 336.8 t/h gas (about 396,800 Sm3/h).
- Export Comp: 7.84 MW, discharge 56.4 C at 180 bara. The tool reports the 0.78 efficiency as polytropic although the input key is `isentropicEfficiency`. Check which basis you want before using the power.

## Assumptions (not sourced, all placeholders)
- Composition is invented (C1 0.80, C2 0.08, C3 0.045, C4 0.025, C5 0.015, C6 0.010, N2 0.005, CO2 0.020). No Gassco, Sodir or field data. No plus-fraction characterization and no water, so no hydrate or TEG study.
- Pressures, temperatures, flow and efficiency are screening values. 180 bara export and 5 C dew-point target are not tied to a Gassco specification.
- Separator sizes are NeqSim defaults. The design report flags HP Sep gas load and inlet momentum as violated (utilization 999): ignore those, the vessels are not sized.

## Known gaps that apply
- NeqSim 3.31.0 does not check that a valve lowers pressure. LP Valve (90 to 10 bara) was checked by hand.
- Separator utilization from gas load factor disagrees with the sizing basis (`docs/process-models.md`).

## Not tested
No comparison with measured data, no report toolkit run (`process-report`), no sensitivity study, no LP branch exercise (needs a two-phase feed).
