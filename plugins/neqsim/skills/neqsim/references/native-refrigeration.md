# Native refrigeration JSON in the selected NeqSim runner

The engineering API is owned by NeqSim core: follow the
[merged native refrigeration JSON contract](https://github.com/equinor/neqsim/pull/6692)
and the [source JSON guide](https://github.com/equinor/neqsim/blob/bd5ac97b3269915dead514b5e3f6228782c7b59b/docs/integration/web_api_json_process_builder.md).
This plugin reference handles host runtime selection, execution and reading the returned state points;
it does not calculate refrigerant thermodynamics or duplicate the native solver.

## Select the runner before constructing the model

Native RefrigerationSystem JSON was merged to NeqSim master on 30 December 2026 at
`bd5ac97b3269915dead514b5e3f6228782c7b59b`. It is not part of the 3.32.0 wheel or the
original 4.0.0-alpha.2 runner tested here. Always discover `getSchema(run_process,input)`
on the **selected** runner: the `x-refrigerationSystem` object advertises the native contract.
A valid generic input alone does not establish availability.

From the skill directory, run the shipped [native process definition](native-refrigeration-cascade.json)
with the following host-side adapter. Choose the development mode only for an authorized
development/master study:

```sh
python scripts/refrigeration_example.py --mode development > native-refrigeration-result.json
```

The adapter starts one local runner using the existing mode mechanism, checks the native schema,
calls `validateInput`, calls `runProcess` only after successful preflight and returns the complete
native JSON result, including quality gate, warnings, canonical processDefinition and provenance.
It fails rather than silently falling back or reporting an incomplete result as a success.
To use a released runtime, explicitly select `--mode stable`; the same capability gate applies.
Record the selected tag or commit and SHA-256 printed by the runner. Do not switch or mix runtimes
without telling the user. If the feature is unavailable, explain it and ask whether the user wants
the separately modelled manual-loop alternative already shipped in the process library
(`ethane-propane-cascade-refrigeration`). Do not substitute it silently.

For an approved variant, copy the process definition and pass
`--input path/to/variant.json`. The example adapter is for native refrigeration-only definitions;
for a larger integrated process use the general MCP process workflow and the same native schema
checks. The ordinary library runner retains its original pinned engine.

## Model basis and interpretation

This public, illustrative two-circuit cascade uses 1,000 kW cold load, ethane evaporating at
−65 °C and condensing at −10 °C, and propane evaporating at −15 °C with condenser cooling medium
25 → 32 °C and 3 K approach. Compressor isentropic efficiencies are 0.75 and 0.78 (fractions).
The native report identifies the actual EOS, economizer, pressures, efficiencies and other basis
values. There is no shared fluid block: each native `RefrigerationSystem` owns its refrigerant;
the cold system precedes the warm system and is referenced by `cascadeCondenserOf`.
The two native instances are linked in one process JSON, not one multi-refrigerant equipment instance.

Choose candidate refrigerants from the required evaporating and condensing temperatures, including
approach, feasible absolute saturation pressures, critical-temperature margin and pressure ratio.
For warmer duties start by comparing a single-stage loop; for deeper refrigeration compare a
cascade with an intermediate temperature sweep. Check maximum pressure, discharge temperature,
refrigerant safety, equipment/vendor restrictions and applicable regulations separately.
Do not prescribe ethane or propane as the optimum or a certified design.

For each circuit read `report[unit].results` for duty, compressor power, electrical power, COP,
circulation, condenser duty and energy residual. Check that the warm evaporator duty equals the
cold condenser duty and the final condenser rejection equals the cold load plus both compressor
shaft powers. Do not substitute electrical input for shaft work in the refrigerant energy balance.
A passing solver gate is not engineering approval.

Source-overlay replay of this exact sample with Java 21 and the alpha.2 dependency runner
produced the following (not a verified released-runtime run):

| Circuit | Evaporator duty (kW) | Shaft power (kW) | Condenser duty (kW) | COP |
|---|---:|---:|---:|---:|
| Ethane | 1,000.000 | 497.171 | 1,497.171 | 2.011 |
| Propane | 1,497.171 | 487.873 | 1,985.044 | 3.069 |

The full combined energy residual was about 0.000000023 kW. Canonical JSON replay recovered the
same condenser duty. Recalculate on the actual selected runner; these are not acceptance values
for arbitrary fluids or equipment.

## P-h state-point plot

Use the report itself; do not recalculate state enthalpies on another model or runner.
For each refrigerant separately, take the actual `suction` and `discharge` of each
`compressorStages` element and the `condenserOutlet`. Plot
`enthalpy_kJ_per_kg` against absolute `pressure_bara` (logarithmic pressure axis);
label component, circuit and stage. State enthalpy reference depends on the model:
do not compare the absolute enthalpies of the two refrigerants as though they share a reference.

This example plots the reported states with no fictitious expansion or saturation curve.
In the returned JSON, the valve outlet and complete flash-tank branch paths are not explicitly
reported, so a closed P-h loop or saturation dome must not be drawn from these points alone.
If a complete cycle is necessary, obtain the missing states and saturation data from the same
native runtime and process model, or use the separately labelled manual-loop model.

```python
import json
from pathlib import Path
import matplotlib.pyplot as plt

result = json.loads(Path("native-refrigeration-result.json").read_text())
assert result["status"] == "success"
assert result["qualityGate"]["verdict"] == "passed"
fig, axes = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
for axis, unit in zip(axes, ("cold", "warm")):
    circuit = result["report"][unit]
    for stage in circuit["compressorStages"]:
        suction, discharge = stage["suction"], stage["discharge"]
        axis.plot(
            [suction["enthalpy_kJ_per_kg"], discharge["enthalpy_kJ_per_kg"]],
            [suction["pressure_bara"], discharge["pressure_bara"]],
            "o-", label=f'{stage["suctionLevel"]} compressor',
        )
    liquid = circuit["condenserOutlet"]
    axis.scatter(liquid["enthalpy_kJ_per_kg"], liquid["pressure_bara"],
                 marker="s", label="Condenser outlet")
    axis.set(title=circuit["designBasis"]["refrigerant"], xlabel="Enthalpy (kJ/kg)",
             ylabel="Absolute pressure (bara)", yscale="log")
    axis.legend()
    axis.grid(True, which="both", alpha=0.3)
fig.suptitle("Reported P-h state points — incomplete cycle paths")
fig.savefig("native-refrigeration-ph.png", dpi=160)
```

The native process framework does not yet constitute qualified refrigeration package design,
and the one-composite-instance requirement, released plugin replay, and full P-h path remain open
in [NeqSim-Colab #865](https://github.com/EvenSol/NeqSim-Colab/issues/865).
