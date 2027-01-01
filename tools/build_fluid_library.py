"""Generate the synthetic reservoir fluids of the fluid library (E300 decks plus metadata).

This is the RECORD of how the shipped decks were made, so a maintainer can remake them with a
newer NeqSim. It is not a plugin feature and adds no characterization logic to the plugin: the
characterization itself is NeqSim's (Pedersen C7+ split, PVT lumping, Peng-Robinson). A reusable
characterization workflow belongs in NeqSim core or the community skills (see
`examples/fluid-characterization/README.md`).

Every composition below is INVENTED for illustration. None is a measured fluid. The C6 cut and the
plus-fraction molar mass and density are assumptions, so the saturation pressures and GORs in the
metadata are model results for these invented inputs, not laboratory values.

    python tools/build_fluid_library.py            # needs `pip install neqsim==3.32.0`

Writes `plugins/neqsim/skills/neqsim/library/fluids/core/<name>.e300` (reservoir fluids) or
`<name>.fluid.json` (gases and liquids with defined components) and `<name>.meta.json`. The reference
values of the defined fluids come from the NeqSim MCP `runFlash` tool; the reservoir values come from
the Java API (the MCP `characterizeFluid` tool needs a bubble point and rejects gas fluids).
"""

import datetime
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/neqsim/skills/neqsim"
OUT = SKILL / "library/fluids/core"
NEQSIM = "3.32.0"
GROUPS = 6
C6 = {"gMol": 86.2, "densityGcm3": 0.664}  # generalised single-carbon-number values, ASSUMED
STD_T_K, STD_P_BARA = 288.15, 1.01325
STD_MOLAR_VOLUME = 8.314462618 * STD_T_K / (STD_P_BARA * 1e5)  # m3/mol, ideal gas

# mol% of the water-free fluid; the rows sum to 100.
SPECS = [
    dict(name="reservoir-dry-gas", kind="gas", tres=100.0,
         title="Dry gas reservoir fluid (synthetic, characterized C7+)",
         comps={"nitrogen": 0.5, "CO2": 1.0, "methane": 95.5, "ethane": 2.0, "propane": 0.6,
                "i-butane": 0.1, "n-butane": 0.1, "i-pentane": 0.05, "n-pentane": 0.05},
         c6=0.1, plus=dict(molPct=0.0, gMol=110.0, densityGcm3=0.75), water=2.0),
    dict(name="reservoir-wet-gas", kind="gas", tres=110.0,
         title="Wet gas reservoir fluid (synthetic, characterized C7+)",
         comps={"nitrogen": 0.6, "CO2": 1.8, "methane": 88.0, "ethane": 4.8, "propane": 2.0,
                "i-butane": 0.5, "n-butane": 0.7, "i-pentane": 0.3, "n-pentane": 0.3},
         c6=0.4, plus=dict(molPct=0.6, gMol=130.0, densityGcm3=0.77), water=2.0),
    dict(name="reservoir-gas-condensate", kind="gas", tres=120.0,
         title="Rich gas condensate reservoir fluid (synthetic, characterized C7+)",
         comps={"nitrogen": 0.4, "CO2": 2.0, "methane": 72.0, "ethane": 7.5, "propane": 4.2,
                "i-butane": 0.9, "n-butane": 1.6, "i-pentane": 0.7, "n-pentane": 0.8},
         c6=1.2, plus=dict(molPct=8.7, gMol=150.0, densityGcm3=0.79), water=3.0),
    dict(name="reservoir-sour-gas", kind="gas", tres=100.0,
         title="Sour gas reservoir fluid with CO2 and H2S (synthetic, characterized C7+)",
         comps={"nitrogen": 0.5, "CO2": 12.0, "H2S": 8.0, "methane": 70.0, "ethane": 4.5,
                "propane": 2.0, "i-butane": 0.4, "n-butane": 0.6, "i-pentane": 0.3,
                "n-pentane": 0.3},
         c6=0.5, plus=dict(molPct=0.9, gMol=120.0, densityGcm3=0.76), water=3.0),
    dict(name="reservoir-volatile-oil", kind="oil", tres=125.0,
         title="Volatile oil reservoir fluid (synthetic, characterized C7+)",
         comps={"nitrogen": 0.3, "CO2": 1.5, "methane": 58.0, "ethane": 7.5, "propane": 4.7,
                "i-butane": 0.9, "n-butane": 2.1, "i-pentane": 0.9, "n-pentane": 1.2},
         c6=1.9, plus=dict(molPct=21.0, gMol=190.0, densityGcm3=0.82), water=5.0),
    dict(name="reservoir-black-oil", kind="oil", tres=95.0,
         title="Black oil reservoir fluid (synthetic, characterized C7+)",
         comps={"nitrogen": 0.2, "CO2": 0.8, "methane": 30.0, "ethane": 5.5, "propane": 4.5,
                "i-butane": 1.0, "n-butane": 2.5, "i-pentane": 1.2, "n-pentane": 1.5},
         c6=3.3, plus=dict(molPct=49.5, gMol=240.0, densityGcm3=0.85), water=5.0),
    dict(name="reservoir-heavy-oil", kind="oil", tres=60.0,
         title="Heavy oil reservoir fluid with low gas content (synthetic, characterized C7+)",
         comps={"nitrogen": 0.1, "CO2": 0.3, "methane": 15.0, "ethane": 1.5, "propane": 1.5,
                "i-butane": 0.5, "n-butane": 1.0, "i-pentane": 0.6, "n-pentane": 0.8},
         c6=2.2, plus=dict(molPct=76.5, gMol=330.0, densityGcm3=0.92), water=8.0),
]


def total(spec):
    return sum(spec["comps"].values()) + spec["c6"] + spec["plus"]["molPct"]


def build(jneqsim, spec, water_pct):
    scale = (100.0 - water_pct) / 100.0
    fluid = jneqsim.thermo.system.SystemPrEos(273.15 + spec["tres"], 200.0)
    fluid.getCharacterization().setTBPModel("PedersenPR")  # before the PR cuts are added
    for name, mol in spec["comps"].items():
        fluid.addComponent(name, mol / 100.0 * scale)
    if water_pct:
        fluid.addComponent("water", water_pct / 100.0)
    fluid.addTBPfraction("C6", spec["c6"] / 100.0 * scale, C6["gMol"] / 1000.0, C6["densityGcm3"])
    plus = spec["plus"]
    if plus["molPct"] > 0:
        fluid.addPlusFraction("C7+", plus["molPct"] / 100.0 * scale, plus["gMol"] / 1000.0,
                              plus["densityGcm3"])
        (fluid.getCharacterization().configureLumping().model("PVTlumpingModel")
         .plusFractionGroups(GROUPS).build())
        fluid.getCharacterization().characterisePlusFraction()
    fluid.createDatabase(True)
    fluid.setMixingRule(2)
    fluid.useVolumeCorrection(True)
    return fluid


def clean(value, digits=4):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) or math.isinf(value) else round(value, digits)


def two_phase(jneqsim, fluid, tres, pressure):
    probe = fluid.clone()
    probe.setTemperature(273.15 + tres)
    probe.setPressure(pressure)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(probe).TPflash()
    return int(probe.getNumberOfPhases()) > 1


def upper_dew_point(jneqsim, fluid, tres, p_max=700.0, step=10.0):
    """Upper dew point at the reservoir temperature from a TP-flash scan, bara (None if none).

    TEMPORARY: `dewPointPressureFlash` returned spurious roots of 1e-5 to 5e-3 bara for the gas
    condensate here instead of the upper dew point (reported in NeqSim-Colab). Remove this scan
    when NeqSim returns the upper dew point or says that none exists.
    """
    pressure = p_max
    while pressure > 1.0 and not two_phase(jneqsim, fluid, tres, pressure):
        pressure -= step
    if pressure <= 1.0 or pressure >= p_max:
        return None
    low, high = pressure, pressure + step  # two-phase at `low`, single phase at `high`
    while high - low > 0.5:
        mid = 0.5 * (low + high)
        low, high = (mid, high) if two_phase(jneqsim, fluid, tres, mid) else (low, mid)
    return round(0.5 * (low + high), 1)


def bubble_point(jneqsim, fluid, tres):
    probe = fluid.clone()
    probe.setTemperature(273.15 + tres)
    try:
        jneqsim.thermodynamicoperations.ThermodynamicOperations(probe).bubblePointPressureFlash(False)
        return clean(probe.getPressure(), 2)
    except Exception:  # noqa: BLE001 - NeqSim raises a Java exception when no point exists
        return None


def stock_flash(jneqsim, fluid):
    """Single-stage flash to 15 C and 1.01325 bara: gas moles and stock-liquid volume per mole."""
    probe = fluid.clone()
    probe.setTemperature(STD_T_K)
    probe.setPressure(STD_P_BARA)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(probe).TPflash()
    probe.initProperties()
    gas_moles, liquid_volume, liquid_density = 0.0, 0.0, None
    for i in range(int(probe.getNumberOfPhases())):
        phase = probe.getPhase(i)
        moles = float(phase.getBeta())
        kind = str(phase.getPhaseTypeName())
        if kind == "gas":
            gas_moles += moles
        elif kind in ("oil", "liquid"):
            density = float(phase.getDensity("kg/m3"))
            liquid_volume += moles * float(phase.getMolarMass()) / density
            liquid_density = density
    return gas_moles, liquid_volume, liquid_density


def computed(jneqsim, fluid, spec, water):
    fluid.init(0)
    gas_moles, liquid_volume, density = stock_flash(jneqsim, fluid)
    gas_volume = gas_moles * STD_MOLAR_VOLUME
    result = {"mixtureMolarMass_gMol": clean(float(fluid.getMolarMass()) * 1000.0, 2)}
    if water:
        # A free water phase is present, so a hydrocarbon saturation point is not defined here.
        result["saturationPressureAtReservoirT_bara"] = None
        result["saturationNote"] = "see the water-free variant; water is a separate phase here"
    elif spec["kind"] == "oil":
        result["saturationType"] = "bubble point"
        result["saturationPressureAtReservoirT_bara"] = bubble_point(jneqsim, fluid, spec["tres"])
    else:
        result["saturationType"] = "upper dew point"
        point = upper_dew_point(jneqsim, fluid, spec["tres"])
        result["saturationPressureAtReservoirT_bara"] = point
        if point is None:
            result["saturationNote"] = "single phase from 1 to 700 bara at the reservoir temperature"
    result["stockTankDensity_kgm3"] = clean(density, 1)
    # With water the stock-tank gas also carries water vapour, so GOR and CGR are only given for the
    # water-free variant.
    if not water and liquid_volume > 0 and gas_volume > 0:
        if spec["kind"] == "oil":
            result["gor_Sm3PerSm3"] = clean(gas_volume / liquid_volume, 1)
        else:
            result["cgr_Sm3PerMSm3"] = clean(liquid_volume / gas_volume * 1e6, 1)
    return result


# Gases and liquids with defined components, mole fractions that sum to 1. All INVENTED.
# `sat` is the saturation point asked of runFlash: (flashType, input value, unit).
RESERVOIR_TYPE = {"dry-gas": "gas", "wet-gas": "gas", "sour-gas": "gas", "gas-condensate": "gas-condensate",
                  "volatile-oil": "oil", "black-oil": "oil", "heavy-oil": "heavy-oil"}
DEFINED = [
    dict(name="lean-natural-gas", kind="gas", eos="SRK", mixingRule="classic", ref=(20.0, 50.0),
         title="Lean natural gas", sat=("dewPointT", 50.0, "bara"),
         comps={"nitrogen": 0.015, "CO2": 0.015, "methane": 0.90, "ethane": 0.05, "propane": 0.012,
                "i-butane": 0.0025, "n-butane": 0.0035, "i-pentane": 0.001, "n-pentane": 0.001}),
    dict(name="sales-natural-gas", kind="gas", eos="SRK", mixingRule="classic", ref=(15.0, 40.0),
         title="Sales (export) natural gas, treated", sat=("dewPointT", 40.0, "bara"),
         comps={"nitrogen": 0.01, "CO2": 0.015, "methane": 0.9275, "ethane": 0.035, "propane": 0.009,
                "i-butane": 0.0015, "n-butane": 0.0015, "i-pentane": 0.0002, "n-pentane": 0.0001,
                "n-hexane": 0.0002}),
    dict(name="rich-natural-gas", kind="gas", eos="SRK", mixingRule="classic", ref=(20.0, 50.0),
         title="Rich natural gas", sat=("dewPointT", 50.0, "bara"),
         comps={"nitrogen": 0.01, "CO2": 0.02, "methane": 0.805, "ethane": 0.08, "propane": 0.04,
                "i-butane": 0.01, "n-butane": 0.015, "i-pentane": 0.005, "n-pentane": 0.005,
                "n-hexane": 0.01}),
    dict(name="sour-natural-gas", kind="gas", eos="SRK", mixingRule="classic", ref=(20.0, 50.0),
         title="Sour natural gas with CO2 and H2S", sat=("dewPointT", 50.0, "bara"),
         comps={"nitrogen": 0.01, "CO2": 0.12, "H2S": 0.08, "methane": 0.71, "ethane": 0.05,
                "propane": 0.02, "n-butane": 0.01}),
    dict(name="co2-rich-ccs-stream", kind="gas", eos="GERG2008", mixingRule="classic", ref=(20.0, 100.0),
         title="CO2-rich stream with light impurities (CCS style)", sat=None,
         comps={"CO2": 0.95, "nitrogen": 0.02, "methane": 0.02, "oxygen": 0.005, "argon": 0.005}),
    dict(name="hydrogen-natural-gas-blend", kind="gas", eos="SRK", mixingRule="classic",
         ref=(20.0, 50.0), title="Natural gas with 20 mol% hydrogen", sat=None,
         comps={"hydrogen": 0.20, "methane": 0.76, "ethane": 0.03, "nitrogen": 0.01}),
    dict(name="wet-natural-gas-cpa", kind="gas", eos="CPA", mixingRule="10", ref=(35.0, 85.0),
         title="Gas with water, for CPA (TEG dehydration style)", sat=None,
         comps={"nitrogen": 0.005, "CO2": 0.02, "methane": 0.8642, "ethane": 0.06, "propane": 0.03,
                "i-butane": 0.005, "n-butane": 0.01, "n-pentane": 0.005, "water": 0.0008}),
    dict(name="lpg-propane-butane", kind="liquid", eos="SRK", mixingRule="classic", ref=(20.0, 10.0),
         title="LPG, propane and butanes", sat=("bubblePointP", 20.0, "C"),
         comps={"propane": 0.60, "i-butane": 0.15, "n-butane": 0.25}),
    dict(name="ngl-c2-c5", kind="liquid", eos="SRK", mixingRule="classic", ref=(20.0, 30.0),
         title="Natural gas liquids, ethane to pentanes", sat=("bubblePointP", 20.0, "C"),
         comps={"ethane": 0.05, "propane": 0.30, "i-butane": 0.15, "n-butane": 0.25,
                "i-pentane": 0.10, "n-pentane": 0.15}),
    dict(name="stabilised-condensate-c5-c10", kind="liquid", eos="SRK", mixingRule="classic",
         ref=(20.0, 1.01325), title="Stabilised condensate as a defined n-alkane blend",
         sat=("bubblePointP", 20.0, "C"),
         comps={"n-pentane": 0.15, "n-hexane": 0.20, "n-heptane": 0.20, "n-octane": 0.20,
                "n-nonane": 0.15, "nC10": 0.10}),
    dict(name="lng-lean", kind="liquid", eos="SRK", mixingRule="classic", ref=(-160.0, 1.5),
         title="Lean LNG", sat=("bubblePointP", -160.0, "C"),
         comps={"methane": 0.92, "ethane": 0.05, "propane": 0.02, "n-butane": 0.005, "nitrogen": 0.005}),
    dict(name="meg-water-30mol", kind="liquid", eos="CPA", mixingRule="10", ref=(20.0, 1.01325),
         title="MEG and water, 30 mol% MEG (about 60 wt%)", sat=None,
         comps={"MEG": 0.30, "water": 0.70}),
]


def flash_case(spec, flash_type, temperature_c, pressure_bara):
    return {"components": spec["comps"], "temperature": temperature_c, "temperatureUnit": "C",
            "pressure": pressure_bara, "pressureUnit": "bara", "eos": spec["eos"],
            "flashType": flash_type}


def run_flash(cases):
    """Send cases to the NeqSim MCP runFlash tool, one Java start, one reply per case."""
    done = subprocess.run([sys.executable, str(SKILL / "scripts/mcp_stdio.py"), "--batch", "runFlash"],
                          input=json.dumps(cases), capture_output=True, text=True, cwd=SKILL, check=True)
    replies = []
    for line in done.stdout.splitlines():
        line = line.strip()
        if line.startswith("{"):
            replies.append(json.loads(json.loads(line)["content"][0]["text"]))
    assert len(replies) == len(cases), (len(replies), len(cases), done.stderr[-500:])
    return replies


def value(node):
    return float(node["value"]) if isinstance(node, dict) and "value" in node else None


def write_defined():
    today = datetime.date.today().isoformat()
    cases, index = [], []
    for spec in DEFINED:
        assert abs(sum(spec["comps"].values()) - 1.0) < 1e-9, (spec["name"], sum(spec["comps"].values()))
        temperature_c, pressure_bara = spec["ref"]
        cases.append(flash_case(spec, "TP", temperature_c, pressure_bara))
        index.append((spec, "TP"))
        if spec["sat"]:
            kind, given, unit = spec["sat"]
            if kind == "dewPointT":
                cases.append(flash_case(spec, kind, temperature_c, given))
            else:
                cases.append(flash_case(spec, kind, given, pressure_bara))
            index.append((spec, kind))
    replies = run_flash(cases)
    out = {spec["name"]: {} for spec in DEFINED}
    for (spec, kind), reply in zip(index, replies):
        gate = reply.get("qualityGate", {}).get("verdict")
        assert reply.get("status") == "success" and gate == "passed", (spec["name"], kind, reply.get("message"))
        fluid = reply["data"]["fluid"]
        flash = reply["data"]["flash"]
        if kind == "TP":
            overall = fluid["properties"].get("overall", {})
            out[spec["name"]]["referenceFlash"] = {
                "flashType": "TP", "temperature_C": spec["ref"][0], "pressure_bara": spec["ref"][1],
                "phases": flash["phases"],
                "density_kgm3": clean(value(overall.get("density")) or fluid.get("density_kgm3"), 2),
                "molarMass_gMol": clean((value(overall.get("molar mass")) or 0) * 1000.0, 2)}
        else:
            conditions = fluid["conditions"]["overall"]
            point = {"flashType": kind, "model": spec["eos"]}
            if kind == "dewPointT":
                point.update(type="dew point temperature", pressure_bara=spec["sat"][1],
                             temperature_C=clean(float(fluid["conditions"]["temperature_K"]) - 273.15, 2))
            else:
                point.update(type="bubble point pressure", temperature_C=spec["sat"][1],
                             pressure_bara=clean(value(conditions["pressure"]), 3))
            out[spec["name"]]["saturation"] = point
    for spec in DEFINED:
        name = spec["name"]
        (OUT / f"{name}.fluid.json").write_text(json.dumps({
            "model": spec["eos"], "mixingRule": spec["mixingRule"],
            "temperature": round(273.15 + spec["ref"][0], 2), "pressure": spec["ref"][1],
            "components": spec["comps"]}, indent=2) + "\n", encoding="utf-8")
        kind_word = spec["kind"]
        meta = {
            "title": spec["title"] + " (synthetic)",
            "description": f"Invented {kind_word} with defined components, {spec['eos']} "
                           f"(NeqSim `fluid` block, mole fractions sum to 1). Reference conditions "
                           f"{spec['ref'][0]:g} C and {spec['ref'][1]:g} bara.",
            "kind": kind_word, "status": "synthetic",
            "tags": [kind_word, spec["eos"], "defined components", "synthetic"],
            "classification": "public", "format": "fluid-json", "file": f"{name}.fluid.json",
            "eos": spec["eos"], "mixingRule": spec["mixingRule"],
            "compositionMolFraction": spec["comps"],
            "computed": out[name],
            "computedBasis": f"NeqSim {NEQSIM} MCP runFlash at the stated conditions. Model results for an "
                             "invented composition, not measured data.",
            "validated": {"neqsim": NEQSIM, "date": today,
                          "notes": "Flashed through the NeqSim MCP runFlash tool, quality gate passed. "
                                   "runFlash 3.32.0 does not accept a mixing rule, so the tool's default "
                                   "mixing rule was used for the reference values."},
            "source": "synthetic: invented composition, generated by tools/build_fluid_library.py",
        }
        (OUT / f"{name}.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        print(name, out[name])



def write_uncharacterized(spec, water, today):
    """Laboratory-style input (recombined mol%, C6 cut, C7+) for NeqSim characterizeFluid: NOT yet characterized."""
    name = spec["name"] + ("-with-water" if water else "") + "-uncharacterized"
    scale = (100.0 - water) / 100.0
    comps = {k: round(v * scale, 4) for k, v in spec["comps"].items()}
    if water:
        comps["water"] = water
    c6 = round(spec["c6"] * scale, 4)
    plus = round(spec["plus"]["molPct"] * scale, 4)
    report = {"eos": "PR", "temperatureC": spec["tres"], "componentsMolPct": comps,
              "tbp": [{"name": "C6", "molPct": c6, **C6}],
              "plus": {"name": "C7+", "molPct": plus, "gMol": spec["plus"]["gMol"],
                       "densityGcm3": spec["plus"]["densityGcm3"]}, "groups": GROUPS}
    assert abs(sum(comps.values()) + c6 + plus - 100.0) < 1e-3, name
    (OUT / f"{name}.lab.json").write_text(json.dumps({"reportJson": report}, indent=2) + "\n", encoding="utf-8")
    mol = dict(comps, C6=c6)
    mol["C7+"] = plus
    meta = {
        "title": spec["title"].replace("characterized C7+", "uncharacterized lab input")
                 + (", with water" if water else ", water-free"),
        "description": "Laboratory-style description of an invented reservoir fluid: recombined mol%, a C6 cut and a "
                       "C7+ plus fraction with molar mass and density. Not yet characterized: run it through the "
                       "NeqSim characterizeFluid tool (or the local Java route in references/lab-to-e300.md) to get "
                       "pseudo-components. The characterized E300 deck of the same fluid is the sibling without "
                       "'-uncharacterized'.",
        "kind": "reservoir", "reservoirType": RESERVOIR_TYPE[spec["name"].replace("reservoir-", "")],
        "status": "synthetic",
        "tags": ["reservoir", "uncharacterized", "lab input", "synthetic"] + (["water"] if water else []),
        "classification": "public", "format": "lab-json", "file": f"{name}.lab.json", "eos": "PR",
        "reservoirTemperature_C": spec["tres"], "compositionMolPct": mol,
        "characterization": {"state": "none", "c6Cut": {**C6, "basis": "assumed"},
                             "plusFraction": {**spec["plus"], "basis": "assumed, invented"}, "groups": GROUPS},
        "computed": {},
        "validated": {"neqsim": NEQSIM, "date": today,
                      "notes": "Checked offline (sums to 100). `fluid_library.py check --run` sends oils without "
                               "water through characterizeFluid; gas and water cases are not run (see the note in "
                               "the library README)."},
        "source": "synthetic: invented composition, generated by tools/build_fluid_library.py",
    }
    (OUT / f"{name}.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(name)


def main():
    from neqsim import jneqsim

    OUT.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today().isoformat()
    for spec in SPECS:
        assert abs(total(spec) - 100.0) < 1e-9, (spec["name"], total(spec))
        for water in (0.0, spec["water"]):
            name = spec["name"] + ("-with-water" if water else "")
            fluid = build(jneqsim, spec, water)
            deck = str(jneqsim.thermo.util.readwrite.EclipseFluidReadWrite.toE300String(fluid, spec["tres"]))
            (OUT / f"{name}.e300").write_text(deck, encoding="ascii", newline="\n")
            n_comp = int(fluid.getNumberOfComponents())
            mol = {k: round(v / 100.0 * (100.0 - water) / 100.0 * 100.0, 4) for k, v in spec["comps"].items()}
            mol["C6"] = round(spec["c6"] * (100.0 - water) / 100.0, 4)
            mol["C7+"] = round(spec["plus"]["molPct"] * (100.0 - water) / 100.0, 4)
            if water:
                mol["water"] = water
            kind_word = "gas" if spec["kind"] == "gas" else "oil"
            meta = {
                "title": spec["title"] + (", with water" if water else ", water-free"),
                "description": (
                    f"Invented {kind_word} reservoir fluid at {spec['tres']:g} C reservoir temperature. "
                    + (f"Contains {water:g} mol% water as a defined fraction (not an equilibrium water "
                       "content), Peng-Robinson water interaction. " if water else "No water component. ")
                    + f"C7+ split by Pedersen, lumped to {GROUPS} PVT groups."),
                "kind": "reservoir",
                "reservoirType": RESERVOIR_TYPE[spec["name"].replace("reservoir-", "")],
                "status": "synthetic",
                "tags": ["reservoir", "E300", "PR", "characterized", kind_word, "synthetic"]
                        + (["water"] if water else []),
                "classification": "public",
                "format": "e300",
                "file": f"{name}.e300",
                "eos": "PR",
                "mixingRule": 2,
                "volumeCorrection": True,
                "reservoirTemperature_C": spec["tres"],
                "numberOfComponents": n_comp,
                "compositionMolPct": mol,
                "characterization": {
                    "tbpModel": "PedersenPR",
                    "c6Cut": {**C6, "basis": "assumed, generalised single-carbon-number values"},
                    "plusFraction": {**spec["plus"], "basis": "assumed, invented"},
                    "lumping": f"PVTlumpingModel, {GROUPS} groups",
                    "tuning": "none: no kij or molar mass was fitted to any data",
                },
                "computed": computed(jneqsim, fluid, spec, water),
                "computedBasis": ("Model results of NeqSim " + NEQSIM + " for these invented inputs "
                                  "(oil bubble point from NeqSim; gas upper dew point from a TP-flash scan at "
                                  "the reservoir temperature; single-stage flash to 15 C and 1.01325 bara, "
                                  "ideal-gas standard volume). Not laboratory values."),
                "validated": {"neqsim": NEQSIM, "date": today,
                              "notes": "Built and read back through NeqSim. Not validated against any "
                                       "measured fluid."},
                "source": "synthetic: invented composition, generated by tools/build_fluid_library.py",
            }
            (OUT / f"{name}.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
            print(name, n_comp, "components", meta["computed"])
    for spec in SPECS:
        for water in (0.0, spec["water"]):
            write_uncharacterized(spec, water, today)
    write_defined()


if __name__ == "__main__":
    sys.exit(main())
