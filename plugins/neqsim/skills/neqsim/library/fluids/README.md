# Fluid library

Ready-made fluids for NeqSim, next to the process library (`../README.md`). Every shipped fluid is **synthetic**:
an invented composition, not a measured fluid. Model results in the metadata (saturation points, GOR, CGR,
densities) are NeqSim 3.32.0 results for those invented inputs, not laboratory data.

```sh
python scripts/fluid_library.py list [--kind reservoir|gas|liquid] [--type gas|gas-condensate|oil|heavy-oil] [--water with|without]
python scripts/fluid_library.py show NAME
python scripts/fluid_library.py flash NAME --temperature 80:C --pressure 50:bara
python scripts/fluid_library.py process-block NAME
python scripts/fluid_library.py add FILE --name MY_NAME      # private, confidential by default
python scripts/fluid_library.py share MY_NAME                # public fluids only, for a pull request
python scripts/fluid_library.py check [--run]
```

## What is in `core/`

| Group | Fluids | Format |
| --- | --- | --- |
| Reservoir fluids, characterized | dry gas, wet gas, sour gas, gas condensate, volatile oil, black oil, heavy oil, each water-free and `-with-water` | E300 deck (`.e300`), PR, mixing rule 2, volume correction, C7+ split by Pedersen and lumped to 6 groups |
| Reservoir fluids, uncharacterized | the same 14 as laboratory input (recombined mol%, C6 cut, C7+ with molar mass and density), named `-uncharacterized` | `.lab.json`, the `reportJson` of the NeqSim `characterizeFluid` tool |
| Natural gases | lean, rich, sales (export), sour (CO2 and H2S), hydrogen blend, wet with water (CPA); plus a CO2-rich stream | `.fluid.json`, a NeqSim `fluid` block |
| Liquids | LPG, NGL, stabilised condensate (C5 to C10), lean LNG, MEG and water (CPA) | `.fluid.json` |

Reservoir types (`reservoirType` in the metadata): `gas`, `gas-condensate`, `oil`, `heavy-oil`.

## Limits to know (NeqSim 3.32.0)

- Water in the reservoir decks is a defined mole fraction, not an equilibrium water content, and is handled with PR
  because CPA cannot be written to E300.
- GOR and CGR are left out of the `-with-water` variants because water vapour distorts them. Saturation points are in
  the water-free sibling.
- The `characterizeFluid` tool needs a bubble point. It fails for gas and condensate fluids, so `check --run`
  characterizes only the water-free oils and compares the bubble point with the characterized deck.
- `runFlash` takes no mixing rule: reference values of the defined fluids use the tool default.
- Upper dew points of the reservoir gases come from a TP-flash scan (TEMPORARY: `dewPointPressureFlash` returned
  spurious roots for the gas condensate).
- `tools/build_fluid_library.py` regenerates the shipped files. It records how they were made and is not a plugin feature.
- Layers: user (private, `$NEQSIM_FLUID_LIBRARY_USER` or `~/.neqsim-fluid-library`), community, core. Keep real
  fluid compositions in the user layer: they can identify a field.
