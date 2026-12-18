# Fluid characterization example: Volve 15/9-19 SR (Pedersen C7+, PR), E300 output

Worked example of turning a public PVT report into a characterized NeqSim fluid and an Eclipse E300 file. It records the method, the evidence level and the NeqSim 3.31.0 problems met on the way. It is an **illustration with a screening-quality fit**, not a validated fluid model.

- Data: Equinor Volve discovery report, tables 7.5 and 7.6 (bottomhole sample TS-29-06, recombined fluid): <https://github.com/equinor/ref-class-concept-select/blob/master/data/volve/reports/md/Discovery_report.md>. The data are public. The E300 file is derived from them and carries no confidential fluid.
- The workflow itself (and any reusable code) belongs in NeqSim core and the community skills, see [NeqSim-Colab #251](https://github.com/EvenSol/NeqSim-Colab/issues/251) and [#252](https://github.com/EvenSol/NeqSim-Colab/issues/252). This folder keeps only the result, the evidence and the host guidance. No characterization code is added to the plugin.
- Tested with NeqSim 3.31.0 (Python wheel). Not tested: other NeqSim versions, the MCP runner, CCE or differential liberation.

## Method
- Peng-Robinson, mixing rule 2, volume correction on (the default). Reservoir temperature 106.2 C is an **assumption** (maximum measured test temperature).
- N2, CO2, C1-nC5 as components. C6-C9 as TBP fractions with generalised single-carbon-number properties (**not from the report**). C10+ (22.90 mol%, 0.916 g/cm3 from the report) as the plus fraction with the Pedersen exponential split, C10-C80, lumped to 6 groups (C10-15, C16-21, C22-27, C28-35, C36-47, C48-79).
- Two fitted parameters: C10+ molar mass 313.8 g/mol (the report gives none; set so the single-flash GOR is 159.1 Sm3/Sm3) and one methane to heavy-lump kij 0.0265 (set so the bubble point is 273.8 bar).
- The plus fraction must be named `C10` in NeqSim 3.31.0, not `C10+` ([NeqSim-Colab #250](https://github.com/EvenSol/NeqSim-Colab/issues/250)). NeqSim 3.32.0 accepts `C10+` and `C7+`. This was checked on an invented composition, not by repeating this example.

## Result, bottle TS-29-06
| Property | Lab | Model | Basis |
|---|---|---|---|
| Bubble point at 106.2 C, bar | 273.8 | 273.8 | fitted |
| GOR single flash, Sm3/Sm3 | 159.1 | 159.1 | fitted |
| Density at bubble point, g/cm3 | 0.701 | 0.710 | check, +1.3% |
| Stock-oil density, g/cm3 | 0.883 | 0.884 | check |
| Bo, m3/Sm3 | 1.505 | 1.487 | check, -1.2% |
| Gas gravity (air = 1) | 0.885 | 0.879 | check, -0.7% |

Stabilized-oil and evolved-gas flash compositions (table 7.5, 15 C and 1.01 bara assumed) were not fitted: gas components N2 to C4 within about 2%, oil components mostly within 10-15%, model CO2 in oil 0.12 mol% against 0 in the lab table, C6-C7 in gas about 20% low.

## Best-practice checks
| Practice | What was done | Result |
|---|---|---|
| Composition quality | Mol% sums checked to 100.0; two bottles compared | Bottles agree within 0.1-0.7 mol% |
| Fixed inputs vs tuned | Only quantities the report does not give were tuned: C10+ molar mass and one kij. C10+ density was kept at the measured value | Two parameters fit two points, so the fit has no spare degrees of freedom |
| Pedersen split then lump | Pedersen split with PVT lumping model | Pb, GOR, Bo and densities unchanged from 3 to 10 groups (kij drifts 0.023 to 0.028). 6 groups kept |
| Volume translation | Default correction on; switching it off | Stock-oil density 0.859 (lab 0.883), GOR 154.7, Bo 1.441. Keep it on |
| Sensitivity to the assumed molar mass | Refit kij at 270 to 360 g/mol | GOR 180 to 142, Bo 1.56 to 1.43, so the GOR constraint pins the molar mass to about +-2 g/mol |
| Hold-out | The second bottle TS-61-04 predicted with no refit | Pb 272.8 (lab 273.2), GOR 157.3 (157.0), Bo 1.482 (1.500), density 0.711 (0.702) |
| EOS choice | SRK fitted the same way needs kij -0.015 and gives Pb 287 bar before tuning (PR 254 bar before tuning) | PR kept; EOS not otherwise compared |
| E300 round trip | Written with `EclipseFluidReadWrite.write`, read back with `readWithPrOmegaB` | Pb 273.83 bar, GOR 159.15, kij preserved |

## Not done
- No CCE, differential liberation, separator test or viscosity data (not in the tables used), so no hold-out on the pressure-volume behaviour away from the bubble point.
- The Whitson gamma split was not compared: it failed with the PedersenPR TBP model on this fluid ("heavy-oil TBP correlation" error).
- Reservoir temperature, C6-C9 properties and C10+ molar mass are assumptions. Not independently validated: do not use for design without the full lab report (Statoil 1993b, not available here).
- The kij tuning is a single-point match and can hide a wrong heavy-end description. Re-tune on CCE and differential liberation data when available.
