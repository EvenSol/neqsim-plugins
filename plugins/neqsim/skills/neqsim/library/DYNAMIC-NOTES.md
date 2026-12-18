# Dynamic cases: what was run and what was found

All runs: NeqSim 3.32.0 runner through the MCP `runDynamic` tool, 2026-12-18. The quality gate said `passed` for every run below. The values are read from the returned transmitter and controller trends.

## Shipped as a demonstration

**`three-stage-hp-trip`** is the NeqSim three-stage example with the feed pressure raised from 60 to 66 bara between 1 s and 3 s (60 s, 0.5 s steps, about 40 s of run time).

- The high-pressure trip acts at 2.0 s, as NeqSim documents. HP pressure falls from 55 to about 35 bara.
- After the trip the IP separator pressure rises to 43 bara (18 at the start) and the LP separator to 50 bara (5 at the start), and the IP level controller sits at its limit. The trend check flags this. Do not read it as a blowdown or relief result.

## Found, and not shipped as working cases

| Case | Disturbance | Result |
| --- | --- | --- |
| Three-stage example, feed flow +10% (50,000 to 55,000 kg/h, 240 s, 118 s run time) | no trip demanded | HP pressure and level follow the loops. IP reaches 137 bara and LP 229 bara. IP and LP levels reach 0.90. LIC-IP stays at 100%. |
| Three-stage example, feed pressure 60 to 62 bara (no trip, 120 s) | no trip demanded | IP reaches 93 bara, LP 121 bara. Same pattern. |
| `two-stage-separation-pressure-level-control`, feed +5% (150 s) | pressure and level loops | HP gas valve at 100% for the run, HP level 0.5 to 0.0, LP pressure 7.7 to 20.7 bara against a 10 bara set point |
| `separator-level-control`, feed +5% (150 s) | level loop only | vessel pressure 30 to 20 bara, level 0.50 to 0.16 |

The last two are in `experimental/` so someone can tune them. The first two are not stored: they are the shipped three-stage case with a different disturbance.

## Things learned about the 3.32.0 inputs

- A pressure loop uses `"measurement": "pressure_bara"` and a **stream** as source (for example `HP.gasOut`). A vessel name as the source gives "Unknown control philosophy stream".
- A level loop uses `"measurement": "levelFraction"` with the vessel as source. Other measurement names tried (`pressure`, `pressureBara`, `vesselPressure`, `separatorPressure`) are rejected.
- `boundarySchedule` is an object: `stream`, increasing `time_seconds` starting at 0, and `pressure_bara` and/or `massFlow_kg_h` arrays of the same length.
- A 300 s run of the 22-unit case takes more than 120 s. The plugin's MCP client times out at 120 s unless the caller sets a longer one. `library.py` sets 30 minutes for dynamic cases.

## Draft issue for `equinor/neqsim` (not filed)

> **`runDynamic` reports `passed` for results that are not physical**
>
> NeqSim 3.32.0 runner. Process: `examples/process-json/three-stage-recompression.json`. `runDynamic` with `duration_seconds` 120, `timeStep_seconds` 1.0 and `boundarySchedule` `{"stream":"Feed","time_seconds":[0,20,50,120],"pressure_bara":[60,60,62,62]}`.
>
> Result: `status` success, `qualityGate.verdict` passed, no warnings. `PT-IP` rises from 18 to 92.7 bara and `PT-LP` from 5 to 121 bara, `LT-IP` and `LT-LP` reach 0.90 and `LIC-IP` stays at 100%. The feed pressure stayed below the 63 bara trip set point.
>
> Expected: a quality-gate warning or failure when a vessel pressure moves far beyond its starting value, a controller output stays at its limit or a level reaches its limit, or a stable result for a 2 bar feed disturbance. A feed flow +10% ramp gives the same pattern (IP 137 and LP 229 bara).

`library.py` carries a small trend check for this until NeqSim does. Delete it (`trend_check` in `scripts/library.py`) when the gate catches such runs.
