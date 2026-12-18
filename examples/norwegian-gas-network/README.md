# Norwegian gas export trunklines: screening model (NeqSim 3.32.0)

**Placement (per `CLAUDE.md`):** this is an example case, not plugin logic. All hydraulics come from the existing NeqSim MCP tool `runPipeline` (Beggs-Brill, SRK), called through the plugin's `mcp_stdio.py --batch`. `model.py` only holds the data table, builds the cases and inverts the results. A reusable "gas network" workflow or a looped-network study belongs upstream (NeqSim `LoopedPipeNetwork`, see skill `neqsim-pipeline-and-terminal-networks`). This was not tested here.

Run: `python model.py OUTDIR [--pout 70]` (about 15 s). Output: `results.json` (committed, `--pout 70`).

## What it does
For each trunkline segment it computes outlet pressure for a grid of inlet pressures (80 to 360 bara) at a fixed flow, then inverts the curve to get the inlet pressure needed for a chosen delivery pressure. Routes are chained from the terminal back to the entry point. The flow on a route is the smallest nameplate capacity on that route, so mass balance holds. Grid points where the pressure collapses fail in NeqSim and are dropped (44 of 240).

## Results (delivery 70 bara, nameplate flow, assumed gas below)
| Route | Flow MSm3/d | Pressure needed at entry (bara) | Intermediate hub (bara) |
| --- | --- | --- | --- |
| Langeled Nyhamna to Easington | 73.8 | 234.7 | Sleipner 157.7 |
| Zeepipe Kollsnes to Zeebrugge | 42.2 | 166.3 | Sleipner 147.0 |
| Europipe II Kårstø to Dornum | 73.5 | 188.3 | none |
| Europipe via Zeepipe IIB, Kollsnes to Dornum | 48.0 | 174.3 | Draupner E 150.2 |
| Franpipe via Zeepipe IIB, Kollsnes to Dunkerque | 54.2 | 190.2 | Draupner E 161.7 |
| Statpipe and Norpipe, Draupner S to Emden | 32.4 | 133.9 | Ekofisk 117.7 |
| Vesterled Heimdal to St Fergus | 35.0 | 143.8 | none |

Plausibility check: a public source gives Langeled design pressures of 250 bar (north leg) and 155 bar (south leg) (GEM wiki, below). The model needs 234.7 and 157.7 bara at full capacity. The south value is slightly above 155, which suggests the assumed wall, roughness or composition is a little pessimistic. This is not a validation against measured data. Nothing here was compared with Gassco flow or pressure data.

## Sources
- Pipeline lengths, diameters and capacities: Gassco, [Det norske gasstransportsystemet 2024](https://gassco.eu/wp-content/uploads/2024/12/Det-norske-gasstransportsystemet-2024.pdf). Cross-checked with the [Gassco transport map page](https://gassco.eu/en/transport-map/). The two disagree in places (Norpipe 431 vs 440 km, Åsgard Transport 707 vs 720 km, Langeled North 627 vs 628 km). The PDF values are used. The Gassco PDF values were read through a web fetch summary, not a local copy, so recheck them against the PDF.
- Langeled design pressures and route: [GEM wiki](https://gem.wiki/Langeled_Gas_Pipeline) (secondary source).
- Plants and network totals (about 8,800 km, about 120 GSm3/y, plants Kårstø 95, Kollsnes 143 MSm3/d): Norwegian Offshore Directorate, [Norskpetroleum.no pipeline system](https://www.norskpetroleum.no/en/production-and-exports/the-oil-and-gas-pipeline-system/) and [onshore facilities](https://www.norskpetroleum.no/en/production-and-exports/onshore-facilites).
- Statpipe and Franpipe history: [Equinor industriminne](https://equinor.industriminne.no/en/the-gas-pipeline-system-arteries-for-exports).

## Assumptions (all are inputs in `model.py`)
- **Gas composition is assumed, not sourced.** No public Gassco composition was found. Mole fractions: CH4 0.905, C2 0.055, C3 0.015, iC4 0.002, nC4 0.003, nC5 0.0005, N2 0.0045, CO2 0.015. Gas is single phase dry export gas. Replace it with a Gassco quality or terminal figure for any real use.
- Inlet temperature 8 C. NeqSim reports no heat exchange along the line in this setup, so outlet temperature stays near 8 C.
- Wall thickness is assumed (25 mm for 40 in and larger, 20 mm for 32 to 36 in) to get inside diameter. Roughness 5 micrometres (coated line). Flat seabed (elevation 0). 20 increments per segment.
- Delivery pressure 70 bara at every terminal is an assumption. Real contract pressures differ and can be set with `--pout`.
- Segments with two diameters in the Gassco table (Åsgard Transport 28/42 in, Europipe 40/42 in) are modelled at one diameter (40 in for Europipe).
- Zeepipe IIB feeds both Europipe I and Franpipe, whose combined nameplate flow (102.2) is above the IIB capacity (80). The routes are run one at a time, so this overload is not modelled.
- Not modelled: upstream rich-gas lines (Åsgard Transport, Statpipe Rich Gas, Kvitebjørn, Polarled, Gjøa, Tampen Link), which carry two-phase gas that needs another composition; Haltenpipe and Vestprosess; compression; processing plants; transients; booking and nomination limits. Entry and exit points are listed in the segment table only.
- The known NeqSim gaps in `CLAUDE.md` do not apply to this single-tool use. The model has no valves. Rerunning `model.py` on 3.32.0 gave the same `results.json` as on 3.31.0.

## Not tested
No comparison with measured flows or pressures. `runPipeline` was checked only for convergence of each point.
