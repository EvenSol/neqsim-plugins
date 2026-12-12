"""Synthetic dry hydrocarbon benchmark. All flow rates are steady state."""

from importlib.metadata import version
import json

from neqsim import jneqsim

eq = jneqsim.process.equipment
FEED = {
    "methane": 0.62,
    "ethane": 0.08,
    "propane": 0.08,
    "n-butane": 0.06,
    "n-heptane": 0.08,
    "nC10": 0.08,
}


def vector(stream):
    fluid = stream.getFluid()
    return [fluid.getComponent(name).getNumberOfmoles() for name in FEED]


def enthalpy(stream):
    return stream.getFluid().getEnthalpy() / 1000.0


def run_case(mp, max_iterations=50):
    if not 2 < mp < 60:
        raise ValueError("Intermediate pressure must lie between LP and HP")
    fluid = jneqsim.thermo.system.SystemSrkEos(323.15, 60.0)
    for key, z in FEED.items():
        fluid.addComponent(key, z)
    fluid.setMixingRule(2)
    feed = eq.stream.Stream("Feed", fluid)
    feed.setFlowRate(100000.0, "kg/hr")
    feed.run()

    def separate(name, stream):
        sep = eq.separator.Separator(name, stream)
        sep.run()
        return sep.getGasOutStream(), sep.getLiquidOutStream()

    def valve(name, stream, pressure):
        v = eq.valve.ThrottlingValve(name, stream)
        v.setOutletPressure(float(pressure))
        v.run()
        return v.getOutletStream()

    def mix(name, a, b):
        m = eq.mixer.Mixer(name)
        m.addStream(a)
        m.addStream(b)
        m.run()
        return m.getOutletStream()

    def compress(name, stream, pressure):
        c = eq.compressor.Compressor(name, stream)
        c.setOutletPressure(float(pressure))
        c.setIsentropicEfficiency(0.75)
        c.run()
        return c.getOutletStream(), c.getPower("kW")

    hp_gas, hp_liq = separate("HP", feed)
    letdown = valve("HP-MP", hp_liq, mp)
    inlet = vector(feed)
    recycle = None
    for iteration in range(1, max_iterations + 1):
        mp_feed = letdown if recycle is None else mix("MP inlet", letdown, recycle)
        mp_gas, mp_liq = separate("MP", mp_feed)
        lp_gas, oil = separate("LP", valve("MP-LP", mp_liq, 2.0))
        lp_out, w1 = compress("LP booster", lp_gas, mp)
        cooler = eq.heatexchanger.Cooler("Intercooler", mix("MP gas", lp_out, mp_gas))
        cooler.setOutTemperature(298.15)
        cooler.run()
        dry_gas, condensate = separate("Knockout", cooler.getOutletStream())
        if recycle is not None:
            error = max(
                abs(a - b)
                for a, b in zip(vector(condensate), vector(recycle), strict=True)
            ) / sum(inlet)
            dh = abs(enthalpy(recycle) - enthalpy(condensate))
            if error < 1e-9 and dh < 1e-4:
                break
        recycle = condensate
    else:
        raise RuntimeError("Condensate recycle failed to converge")

    boosted, w2 = compress("MP booster", dry_gas, 60.0)
    gas = mix("Gas export", hp_gas, boosted)
    residual = {
        name: z - a - b
        for name, z, a, b in zip(FEED, inlet, vector(oil), vector(gas), strict=True)
    }
    power = w1 + w2
    duty = cooler.getDuty("kW")
    energy = enthalpy(feed) + power + duty - enthalpy(oil) - enthalpy(gas)
    mass = (
        feed.getFlowRate("kg/hr") - gas.getFlowRate("kg/hr") - oil.getFlowRate("kg/hr")
    )
    return dict(
        mp_bara=mp,
        iterations=iteration,
        liquid_kg_h=oil.getFlowRate("kg/hr"),
        gas_kg_h=gas.getFlowRate("kg/hr"),
        recycle_kg_h=condensate.getFlowRate("kg/hr"),
        recycle_max_mol_fraction=error,
        recycle_delta_kW=dh,
        shaft_kW=power,
        cooling_signed_kW=duty,
        energy_residual_kW=energy,
        mass_residual_kg_h=mass,
        component_residual_mol_s=residual,
    )


def screen():
    rows = [run_case(x) for x in (8, 12, 16)]
    for r in rows:
        if not (
            abs(r["mass_residual_kg_h"]) < 1e-3
            and abs(r["energy_residual_kW"]) < 1e-3
            and all(abs(x) < 1e-6 for x in r["component_residual_mol_s"].values())
            and r["shaft_kW"] > 0
            and r["cooling_signed_kW"] < 0
            and r["recycle_kg_h"] > 0
        ):
            raise ValueError("Failed train balance or missing duty")
        r["feasible"] = r["shaft_kW"] <= 750 and r["recycle_kg_h"] <= 1000
    feasible = [r for r in rows if r["feasible"]]
    if not feasible:
        raise ValueError("No feasible candidate")
    return {
        "engine": version("neqsim"),
        "model": "SRK",
        "feed_mole_fractions": FEED,
        "feed_kg_h": 100000,
        "feed_temperature_C": 50,
        "hp_bara": 60,
        "lp_bara": 2,
        "isentropic_efficiency": 0.75,
        "intercooler_C": 25,
        "shaft_limit_kW": 750,
        "recycle_limit_kg_h": 1000,
        "selected_mp_bara": max(feasible, key=lambda row: row["liquid_kg_h"])[
            "mp_bara"
        ],
        "cases": rows,
    }


def report(study):
    lines = [
        "# Three-stage separation screening",
        "",
        f'NeqSim {study["engine"]} with SRK. Synthetic feed at 60 bara and 50 °C, 100,000 kg/h. '
        "The LP separator runs at 2 bara. Both boosters use 75% isentropic efficiency. "
        "The MP cooler outlet is 25 °C. No water, pressure losses in piping or product quality constraints are modelled.",
        "",
        "~~~mermaid",
        "flowchart TD",
        "  F[Feed] --> H[HP separator]",
        "  H -->|Liquid via valve| M[MP separator]",
        "  M -->|Liquid via valve| L[LP separator]",
        "  L -->|Gas| C[LP booster]",
        "  C --> T[MP mixer and cooler]",
        "  M -->|Gas| T",
        "  T --> K[Knockout drum]",
        "  K -->|Condensate| M",
        "  K -->|Gas| B[MP booster]",
        "  B --> E[Export mixer]",
        "  H -->|Gas| E",
        "  L --> O[Liquid product]",
        "~~~",
        "",
        "| MP bara | Liquid kg/h | Gas kg/h | Shaft kW | Recycle kg/h | Cooling kW removed | Feasible |",
        "|---:|---:|---:|---:|---:|---:|:---|",
    ]
    for r in study["cases"]:
        lines.append(
            f'| {r["mp_bara"]} | {r["liquid_kg_h"]:.1f} | {r["gas_kg_h"]:.1f} | {r["shaft_kW"]:.1f} | {r["recycle_kg_h"]:.1f} | {-r["cooling_signed_kW"]:.1f} | {r["feasible"]} |'
        )
    lines.extend(
        [
            "",
            f'Best feasible tested pressure for liquid recovery is {study["selected_mp_bara"]} bara. '
            "The illustrative bounds are 750 kW shaft power and 1,000 kg/h condensate recycle. "
            "Only three points were considered. External balance residuals are recorded in the JSON. "
            "Independent measurements and equipment limits are needed for a design decision.",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    import sys
    from pathlib import Path

    study = screen()
    if study["selected_mp_bara"] != 12:
        raise ValueError("Review changed screening result")
    try:
        run_case(12, max_iterations=1)
    except RuntimeError as exc:
        if "failed to converge" not in str(exc):
            raise
    else:
        raise AssertionError("An incomplete recycle was accepted")
    if len(sys.argv) > 1:
        output = Path(sys.argv[1])
        output.mkdir(parents=True, exist_ok=False)
        (output / "study.json").write_text(
            json.dumps(study, indent=2, allow_nan=False), encoding="utf-8"
        )
        (output / "study.md").write_text(report(study), encoding="utf-8")
    print(report(study))
