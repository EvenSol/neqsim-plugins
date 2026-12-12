"""Dry CO2 gas compression with intercooling and short isothermal export line."""

import json
import math
import sys
from importlib.metadata import version
from pathlib import Path

from neqsim import jneqsim as n

eq = n.process.equipment


def case(intercooler_c):
    system = n.thermo.system.SystemPrEos(313.15, 5.0)
    system.addComponent("CO2", 1.0)
    system.setMixingRule(2)
    feed = eq.stream.Stream("CO2", system)
    feed.setFlowRate(36000.0, "kg/hr")
    feed.run()
    stream = feed
    powers = []
    duties = []
    for i, (pressure, temperature) in enumerate(((18.0, intercooler_c), (60.0, 50.0))):
        compressor = eq.compressor.Compressor("Compressor " + str(i), stream)
        compressor.setOutletPressure(pressure)
        compressor.setIsentropicEfficiency(0.78)
        compressor.run()
        powers.append(compressor.getPower("kW"))
        cooler = eq.heatexchanger.Cooler(
            "Cooler " + str(i), compressor.getOutletStream()
        )
        cooler.setOutTemperature(temperature + 273.15)
        cooler.run()
        duties.append(cooler.getDuty("kW"))
        stream = cooler.getOutletStream()
        if (
            stream.getFluid().getNumberOfPhases() != 1
            or not stream.getFluid().hasPhaseType("gas")
        ):
            raise ValueError("Expected dry gas after cooling")
    pipe = eq.pipeline.PipeBeggsAndBrills("Gas line", stream)
    pipe.setLength(1000.0)
    pipe.setDiameter(0.2)
    pipe.setNumberOfIncrements(20)
    pipe.setRunIsothermal(True)
    pipe.run()
    outlet = pipe.getOutletStream()
    imbalance = (
        (feed.getFluid().getEnthalpy() - stream.getFluid().getEnthalpy()) / 1000
        + sum(powers)
        + sum(duties)
    )
    if not (
        0 < outlet.getPressure() < 60
        and abs(imbalance) < 1e-3
        and math.isclose(outlet.getFlowRate("kg/hr"), 36000.0, rel_tol=1e-8)
    ):
        raise ValueError("Check line pressure, mass or train energy")
    return dict(
        intercooler_C=intercooler_c,
        power_kW=powers,
        cooler_kW=duties,
        compression_kWh_per_tonne=sum(powers) / 36,
        train_energy_residual_kW=imbalance,
        outlet_bara=outlet.getPressure(),
    )


if __name__ == "__main__":
    cases = [case(c) for c in (30.0, 40.0)]
    assert cases[0]["compression_kWh_per_tonne"] < cases[1]["compression_kWh_per_tonne"]
    result = dict(neqsim=version("neqsim"), model="PR", cases=cases)
    print(json.dumps(result, allow_nan=False))
    if len(sys.argv) > 1:
        with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, allow_nan=False)
