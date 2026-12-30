"""Synthetic pressure snapshots with NeqSim well inflow, gathering, separation and export."""

import math
import sys
from pathlib import Path

# Hosts that set PYTHONSAFEPATH=1 (or run python -P) omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from field_data import (
    BOTTOMHOLE_BARA,
    LIQUID_PI_SM3_DAY_BAR,
    RESERVOIR_TEMPERATURE_K,
    STOCK_TANK_BARA,
    STOCK_TANK_TEMPERATURE_K,
)
from separation_train import FEED, enthalpy, eq, jneqsim, train, vector


def fluid_at(temperature, pressure):
    fluid = jneqsim.thermo.system.SystemSrkEos(temperature, float(pressure))
    for name, x in FEED.items():
        fluid.addComponent(name, x)
    fluid.setMixingRule(2)
    return fluid


def flash(fluid):
    jneqsim.thermodynamicoperations.ThermodynamicOperations(fluid).TPflash()
    fluid.initProperties()
    return fluid


def field_basis():
    # Use the same recombined feed for the reservoir bubble point and for a
    # declared single-stage stock-tank flash. Do not use liquid density alone:
    # the produced wellstream also carries gas liberated at stock-tank conditions.
    bubble = fluid_at(RESERVOIR_TEMPERATURE_K, 200.0)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(
        bubble
    ).bubblePointPressureFlash(False)
    pb = bubble.getPressure("bara")
    stock = flash(fluid_at(STOCK_TANK_TEMPERATURE_K, STOCK_TANK_BARA))
    if not stock.hasPhaseType("oil"):
        raise ValueError("Stock-tank flash did not retain oil")
    liquid_volume = stock.getPhase("oil").getVolume("m3")
    total_mass = stock.getTotalNumberOfMoles() * stock.getMolarMass()
    if not all(math.isfinite(x) and x > 0 for x in (pb, liquid_volume, total_mass)):
        raise ValueError("Invalid bubble-point or stock-tank mass-volume basis")
    if not pb > BOTTOMHOLE_BARA:
        raise ValueError(
            "Reference oil study requires bottomhole pressure below bubble point"
        )
    return {
        "law": "composite linear/Vogel",
        "bubble_point_bara": pb,
        "bottomhole_bara": BOTTOMHOLE_BARA,
        "reservoir_temperature_K": RESERVOIR_TEMPERATURE_K,
        "liquid_pi_sm3_day_bar": dict(LIQUID_PI_SM3_DAY_BAR),
        "coefficient_source": "illustrative synthetic assumptions, not well tests",
        "stock_tank_temperature_K": STOCK_TANK_TEMPERATURE_K,
        "stock_tank_bara": STOCK_TANK_BARA,
        "stock_tank_basis": "single-stage SRK flash of recombined feed",
        "produced_mass_kg_per_stock_tank_sm3": total_mass / liquid_volume,
    }


def snapshot(stream):
    return {
        "kg_h": stream.getFlowRate("kg/hr"),
        "bara": stream.getPressure("bara"),
        "degC": stream.getTemperature("C"),
        "enthalpy_kW": enthalpy(stream),
        "mol_s": dict(zip(FEED, vector(stream), strict=True)),
    }


def line(tag, feed, length, elevation, diameter):
    pipe = eq.pipeline.PipeBeggsAndBrills(tag, feed)
    pipe.setLength(float(length))
    pipe.setDiameter(float(diameter))
    pipe.setElevation(float(elevation))
    pipe.setNumberOfIncrements(12)
    pipe.setRunIsothermal(True)
    pipe.run()
    outlet = pipe.getOutletStream()
    if not 0 < outlet.getPressure() <= feed.getPressure():
        raise ValueError("Invalid pressure across " + tag)
    return outlet


def choke(tag, stream, pressure):
    if stream.getPressure() < pressure:
        raise ValueError("Insufficient pressure at " + tag)
    valve = eq.valve.ThrottlingValve(tag, stream)
    valve.setOutletPressure(float(pressure))
    valve.run()
    return valve.getOutletStream()


def gather(pressure, basis=None):
    basis = field_basis() if basis is None else basis
    pb = basis["bubble_point_bara"]
    pwf = basis["bottomhole_bara"]
    factor = basis["produced_mass_kg_per_stock_tank_sm3"]
    if not math.isfinite(pressure) or pressure <= pwf:
        raise ValueError("Reservoir pressure must exceed flowing bottomhole pressure")
    headers = eq.mixer.Mixer("Gathering header")
    streams = {}
    for tag, pi in basis["liquid_pi_sm3_day_bar"].items():
        fluid = fluid_at(RESERVOIR_TEMPERATURE_K, pressure)
        reservoir = eq.stream.Stream("Reservoir " + tag, fluid)
        # Seed the stream at positive rate; WellFlow sets the produced mass rate.
        reservoir.setFlowRate(1.0, "kg/sec")
        reservoir.run()
        well = eq.reservoir.WellFlow("Well " + tag)
        well.setInletStream(reservoir)
        ipr = eq.reservoir.InflowPerformance.composite(pi, pressure, pb)
        well.setInflowPerformance(ipr)
        well.setProducedMassPerStockTankVolume(factor)
        well.setOutletPressure(pwf, "bara")
        well.solveFlowFromOutletPressure(True)
        well.run()
        bh = well.getOutletStream()
        if not (
            bh.getFluid().hasPhaseType("gas") and bh.getFluid().hasPhaseType("oil")
        ):
            raise ValueError("Reference oil study requires gas and oil at bottomhole")
        liquid_rate = well.getLiquidRate()
        if not (
            liquid_rate > 0
            and math.isclose(liquid_rate, ipr.rate(pwf), rel_tol=1e-6)
            and math.isclose(
                bh.getFlowRate("kg/hr"), liquid_rate * factor / 24, rel_tol=1e-6
            )
        ):
            raise ValueError("Liquid inflow or produced mass mismatch")
        wh = line("Tubing " + tag, bh, 1500, 1200, 0.15)
        headers.addStream(choke("Choke " + tag, wh, 90))
        streams[tag + " bottomhole"] = {
            **snapshot(bh),
            "inflow": {
                "stock_tank_liquid_sm3_day": liquid_rate,
                "reservoir_phase_types": [
                    str(reservoir.getFluid().getPhase(i).getType())
                    for i in range(reservoir.getFluid().getNumberOfPhases())
                ],
                "bottomhole_phase_types": [
                    str(bh.getFluid().getPhase(i).getType())
                    for i in range(bh.getFluid().getNumberOfPhases())
                ],
            },
        }
        streams[tag + " wellhead"] = snapshot(wh)
    headers.run()
    mixed = headers.getOutletStream()
    arrival = line("Flowline", mixed, 5000, 0, 0.25)
    riser = line("Riser", arrival, 150, 120, 0.25)
    inlet = choke("HP inlet", riser, 60)
    streams.update(
        {
            "Header": snapshot(mixed),
            "Riser base": snapshot(arrival),
            "Host": snapshot(riser),
            "HP feed": snapshot(inlet),
        }
    )
    return inlet, streams


def export(inlet, streams, mp):
    result, gas, oil = train(inlet, mp)
    c = eq.compressor.Compressor("Sales booster", gas)
    c.setOutletPressure(100.0)
    c.setIsentropicEfficiency(0.78)
    c.run()
    cooler = eq.heatexchanger.Cooler("Aftercooler", c.getOutletStream())
    cooler.setOutTemperature(313.15)
    cooler.run()
    drum = eq.separator.Separator("Export knockout", cooler.getOutletStream())
    drum.run()
    delivery = line("Export line", drum.getGasOutStream(), 10000, 0, 0.30)
    liquid = drum.getLiquidOutStream()
    streams = {
        **streams,
        "LP oil": snapshot(oil),
        "Recombined gas": snapshot(gas),
        "Export liquid": snapshot(liquid),
        "Delivery": snapshot(delivery),
    }
    inputs = [streams[k + " bottomhole"] for k in ("A", "B")]
    outputs = [streams[k] for k in ("LP oil", "Export liquid", "Delivery")]
    mass = sum(x["kg_h"] for x in inputs) - sum(x["kg_h"] for x in outputs)
    balance = {
        k: sum(x["mol_s"][k] for x in inputs) - sum(x["mol_s"][k] for x in outputs)
        for k in FEED
    }
    work = c.getPower("kW")
    heat = cooler.getDuty("kW")
    energy = (
        enthalpy(inlet)
        + result["shaft_kW"]
        + result["cooling_signed_kW"]
        + work
        + heat
        - enthalpy(oil)
        - enthalpy(liquid)
        - enthalpy(drum.getGasOutStream())
    )
    if not (
        abs(mass) < 1e-3
        and all(abs(x) < 1e-6 for x in balance.values())
        and abs(energy) < 1e-3
        and work > 0
    ):
        raise ValueError(f"Field closure failed {mass}, {balance}, {energy}")
    return dict(
        train=result,
        streams=streams,
        export_power_kW=work,
        export_cooling_kW=heat,
        power_kW=work + result["shaft_kW"],
        mass_residual_kg_h=mass,
        boundary_residual_mol_s=balance,
        host_energy_residual_kW=energy,
    )
