| Trial | Parent | Fidelity | Changed | Status | export_oil_Sm3_per_d | tie_in_rate_kg_per_h | Max utilisation | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-001 |  | screening | start | feasible | 20,471 | 363,011 | 0.95 (recompression_power_MW) |  |
| T-002 | T-001 | screening | arrival_pressure_bara 70.0→40 | infeasible | 21,718 | 413,569 | 1.72 (export_compressor_power_MW) | reject |
| T-003 | T-001 | screening | arrival_pressure_bara 70.0→55 | infeasible | 21,173 | 391,143 | 1.17 (export_compressor_power_MW) | reject |
| T-004 | T-001 | screening | oil_heater_temperature_C 60.0→50 | feasible | 20,644 | 363,011 | 0.93 (recompression_power_MW) | park |
| T-005 | T-001 | screening | second_stage_pressure_bara 20.0→24 | feasible | 20,428 | 363,011 | 0.97 (recompression_power_MW) | reject |
| T-006 | T-001 | screening | none (re-run) | feasible | 20,471 | 363,011 | 0.95 (recompression_power_MW) |  |
| T-007 | T-001 | screening | oil_heater_temperature_C 60.0→45 | feasible | 20,610 | 363,011 | 0.93 (recompression_power_MW) | adopt |
| T-008 | T-001 | screening | arrival_pressure_bara 70.0→63 | unknown |  | 377,178 | network not converged | park |
| T-009 | T-001 | screening | second_stage_pressure_bara 20.0→15 | feasible | 20,520 | 363,011 | 0.98 (recompression_power_MW) | park |
| T-010 | T-001 | screening | trunkline_id_m 0.3→0.35 | feasible | 20,918 | 381,283 | 0.97 (recompression_power_MW) | adopt |
| T-011 | T-001 | screening | arrival_pressure_bara 70.0→65 | feasible | 20,731 | 373,378 | 0.91 (export_compressor_power_MW) |  |
| T-012 | T-001 | screening | arrival_pressure_bara 70.0→61 | infeasible | 20,906 | 380,375 | 1.00 (export_compressor_power_MW) | reject |
| T-013 | T-010 | screening | oil_heater_temperature_C 60.0→45 | feasible | 21,058 | 381,283 | 0.95 (recompression_power_MW) |  |
| T-014 | T-010 | screening | oil_heater_temperature_C 60.0→45, trunkline_id_m 0.35→0.4 | feasible | 21,276 | 390,187 | 0.96 (recompression_power_MW) | adopt |
| T-015 | T-014 | screening | arrival_pressure_bara 70.0→64 | feasible | 21,610 | 403,888 | 0.97 (export_compressor_power_MW) |  |
| T-016 | T-014 | screening | arrival_pressure_bara 70.0→62.5 | infeasible | 21,689 | 407,141 | 1.01 (export_compressor_power_MW) | reject |
| T-017 | T-014 | screening | arrival_pressure_bara 70.0→64, second_stage_pressure_bara 20.0→15 | feasible | 21,678 | 403,888 | 0.97 (export_compressor_power_MW) |  |
| T-018 | T-014 | screening | arrival_pressure_bara 70.0→64, second_stage_pressure_bara 20.0→11 | feasible | 21,722 | 403,888 | 0.97 (export_compressor_power_MW) | adopt |
| T-019 | T-018 | screening | second_stage_pressure_bara 11→8 | infeasible | 21,729 | 403,888 | 1.07 (recompression_power_MW) | reject |
| T-020 | T-006 | verification | none (re-run) | feasible | 17,987 | 265,024 | 0.81 (recompression_power_MW) | park |
| T-021 | T-018 | verification | none (re-run) | feasible | 18,684 | 289,984 | 0.81 (export_compressor_power_MW) | park |
| T-022 | T-021 | verification | arrival_pressure_bara 64→58 | feasible | 18,940 | 300,455 | 0.95 (export_compressor_power_MW) | park |
| T-023 | T-021 | verification | arrival_pressure_bara 64→54 | infeasible | 19,098 | 306,906 | 1.05 (export_compressor_power_MW) | park |
| T-024 | T-006 | verification | none (re-run) | feasible | 18,108 | 266,592 | 0.83 (recompression_power_MW) |  |
| T-025 | T-018 | verification | none (re-run) | feasible | 18,896 | 290,883 | 0.85 (export_oil_rvp_bara) |  |
| T-026 | T-018 | verification | arrival_pressure_bara 64→60 | feasible | 19,071 | 297,986 | 0.91 (export_compressor_power_MW) | adopt |
| T-027 | T-018 | screening | none (re-run) | feasible | 21,722 | 403,888 | 0.97 (export_compressor_power_MW) |  |

**T-001** hypothesis: Reference: host as operated today with all four new wells fully open. Establishes the baseline that later trials are compared with.

**T-002** hypothesis: Subsea view: the wells are back-pressure limited, so dropping arrival pressure from 70 to 40 bara should give the largest gain in well rate.

**T-003** hypothesis: Half step: 55 bara arrival to see how fast the host limits approach as arrival pressure falls.

**T-004** hypothesis: Export oil RVP is at 75% of the limit. A cooler second stage (50 C) should keep more light ends in the oil and add export volume without touching the wells.

**T-005** hypothesis: Recompression is the tightest limit at 95%. Raising second-stage pressure from 20 to 24 bara should unload the MP recompressor.

**D-001** reject T-002, T-003: Local gain, system failure. Well rate rose 14% at 40 bara and 8% at 55 bara, but the export compressor needs 172% and 117% of its rating and the inlet separator is overloaded at 40 bara. Arrival pressure can only fall as far as the export compressor allows.

**D-002** reject T-005: Hypothesis wrong: a higher second-stage pressure raised total recompression load from 95% to 97% and lost oil.

**D-003** park T-004: Model artefact. At 50 C the oil heater has a negative duty, so the model was cooling the oil, which the real heater cannot do. Fix the model before using this result.

**T-006** hypothesis: Model revision (heater can no longer cool). Re-run the reference to confirm that it is unchanged.

**T-007** hypothesis: With the heater fixed: heater set below the valve outlet temperature, so it is off. Expect more oil, RVP closer to its limit and no heater duty.

**T-008** hypothesis: Find the edge of the export compressor limit: 63 bara arrival.

**T-009** hypothesis: Lower second-stage pressure (15 bara) to test the opposite direction from T-005.

**T-010** hypothesis: Design change instead of an operating change: a 0.35 m trunkline lowers flowline pressure drop, so the wells see less back-pressure at the same arrival pressure.

**D-004** adopt T-007: Heater off adds 139 Sm3/d of export oil with RVP at 84% of the limit and frees the heater. Carry forward.

**D-005** park T-008: Not a result. The network solver did not converge in 100 iterations at 63 bara, so nothing is concluded about this design. Probe neighbouring pressures.

**D-006** park T-009: Small oil gain (+49 Sm3/d) for more recompression load (98%). Keep 20 bara for now.

**D-007** adopt T-010: A 0.35 m trunkline adds 447 Sm3/d at unchanged arrival pressure with all limits met. Carry forward as the design candidate; its cost is not modelled here.

**T-011** hypothesis: Neighbour of the unconverged point: 65 bara arrival.

**T-012** hypothesis: Neighbour of the unconverged point: 61 bara arrival.

**T-013** hypothesis: Combine the two adopted changes: heater off and 0.35 m trunkline.

**T-014** hypothesis: Larger trunkline still (0.40 m) with heater off: does the gain continue or does recompression stop it?

**D-008** reject T-012: 61 bara puts the export compressor at 100.2% of rating. The limit sits just above 61 bara for the 0.30 m trunkline.

**D-009** adopt T-014: 0.40 m trunkline with heater off gives 21 276 Sm3/d, +3.9% on the reference, all limits met. Best so far.

**T-015** hypothesis: Now move arrival pressure with the adopted design: 64 bara. Expect export compressor near 95% and recompression to unload.

**T-016** hypothesis: Push closer to the compressor limit: 62.5 bara.

**T-017** hypothesis: Lower arrival pressure unloads recompression, which makes room for the lower second-stage pressure parked in T-009: 64 bara arrival with 15 bara second stage.

**T-018** hypothesis: Same idea, further: 64 bara arrival with 11 bara second stage.

**D-010** reject T-016: 62.5 bara puts the export compressor at 100.6% with the larger trunkline. 64 bara is the working arrival pressure.

**D-011** adopt T-018: 64 bara arrival, 11 bara second stage, heater off, 0.40 m trunkline: 21 722 Sm3/d, +6.1% on the reference, highest limit 97% (export compressor). Best screening design.

**T-019** hypothesis: One more step in second-stage pressure (8 bara) to see whether recompression or RVP stops the gain first.

**T-020** hypothesis: Screening is done at a fixed 60 C. Verify the reference with the thermal, compositional network (90 C reservoir, heat loss along the route) before trusting the comparison.

**T-021** hypothesis: Verify the best screening design at the higher fidelity.

**D-012** reject T-019: 8 bara second stage overloads recompression (107%) for 8 Sm3/d. 11 bara stays.

**D-013** verify T-020, T-021: The ranking holds at the higher fidelity but the numbers move. Tie-in rate is 27% lower than in screening for both designs, the gain from the reference shrinks from 6.1% to 3.9%, and the export compressor is at 81% instead of 97%. The screening optimum is therefore not the verified optimum: there is unused compressor capacity at this fidelity.

**T-022** hypothesis: Use the compressor headroom seen at the higher fidelity: 58 bara arrival.

**T-023** hypothesis: And 54 bara, to bracket the export compressor limit at this fidelity.

**D-014** park T-020, T-021, T-022, T-023: Correction. These four verification runs had no heat loss configured: the fluid arrived at 91 C from a 90 C reservoir after 19 km of subsea line. The hypothesis text of T-020 said heat loss was included, which was wrong. D-013 stands only as an observation that fidelity changes the numbers. The model is revised to add seabed heat loss (U = 5 W/m2K, 4 C) on flowlines and riser and the verification is repeated.

**T-024** hypothesis: Verification repeated with seabed heat loss: the reference.

**T-025** hypothesis: Verification repeated with seabed heat loss: the best screening design (T-018).

**T-026** hypothesis: Verification with heat loss at 60 bara arrival, to see where the export compressor limit sits at this fidelity.

**D-015** adopt T-026: Recommended design at the verification fidelity: 60 bara arrival, 11 bara second stage, heater off, 0.40 m trunkline. 19 071 Sm3/d against 18 108 for the verified reference (T-024), +5.3%, highest limit 91% (export compressor). Screening found the direction; the verified optimum sits 4 bar lower in arrival pressure than the screening optimum. Open: the two fidelities differ by 27% in tie-in rate and a 90 C isothermal run moves the screening rate by only +2%, so temperature does not explain the gap. Neither level is validated against field data.

**T-027** hypothesis: Re-run of the best screening design under the final model revision, to confirm that the revision did not change screening results.

