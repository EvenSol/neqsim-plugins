"""Open synthetic tie-in case: four subsea wells through two templates into an existing host.

One call to :func:`evaluate` runs the subsea network and the host process for one
set of decisions and returns rates, loads, constraint margins and solver status.
All data are synthetic. Screening level only.
"""

import json
import time

from neqsim import jneqsim

LoopedPipeNetwork = jneqsim.process.equipment.network.LoopedPipeNetwork
_equipment = jneqsim.process.equipment

# Mole basis. Same defined-component fluid family for the new wells and the host.
TIE_IN_FLUID = {
    "nitrogen": 0.5, "CO2": 1.5, "methane": 60.0, "ethane": 6.0, "propane": 4.0,
    "i-butane": 1.0, "n-butane": 2.0, "i-pentane": 1.0, "n-pentane": 1.5,
    "n-hexane": 2.0, "n-heptane": 4.0, "n-octane": 5.0, "n-nonane": 4.0,
    "nC10": 6.0, "nC12": 6.0, "nC15": 5.0, "nC20": 4.5, "water": 8.0,
}
HOST_FLUID = {
    "nitrogen": 0.4, "CO2": 1.0, "methane": 50.0, "ethane": 5.0, "propane": 4.0,
    "i-butane": 1.0, "n-butane": 2.5, "i-pentane": 1.2, "n-pentane": 1.8,
    "n-hexane": 2.6, "n-heptane": 5.0, "n-octane": 6.0, "n-nonane": 5.0,
    "nC10": 7.0, "nC12": 7.0, "nC15": 6.0, "nC20": 5.5, "water": 13.0,
}
# name, template, reservoir pressure [bara], productivity index [kg/s/Pa]
WELLS = [
    ("W1", "T1", 330.0, 1.2e-5),
    ("W2", "T1", 320.0, 0.8e-5),
    ("W3", "T2", 335.0, 1.4e-5),
    ("W4", "T2", 285.0, 0.6e-5),
]
BASIS = {
    "well_depth_m": 2500.0, "tubing_id_m": 0.12, "choke_coefficient": 3000.0,
    "flowline_T1_PLEM_m": 4000.0, "flowline_T2_PLEM_m": 7000.0, "flowline_id_m": 0.20,
    "trunkline_m": 8000.0, "riser_m": 350.0, "riser_id_m": 0.30,
    "screening_temperature_C": 60.0, "reservoir_temperature_C": 90.0,
    "seabed_temperature_C": 4.0, "flowline_U_W_per_m2K": 5.0,
    "host_feed_kg_per_h": 450000.0, "host_feed_temperature_C": 50.0,
    "third_stage_pressure_bara": 1.8, "export_gas_pressure_bara": 150.0,
    "cooler_temperature_C": 30.0, "polytropic_efficiency": 0.75,
    "inlet_separator_id_m": 2.0, "inlet_separator_gas_area_fraction": 0.5,
}
# Synthetic design limits of the existing host.
LIMITS = {
    "export_compressor_power_MW": 5.5,
    "recompression_power_MW": 6.2,
    "inlet_separator_K_m_per_s": 0.11,
    "export_oil_rvp_bara": 0.83,
    "oil_heater_duty_MW": 5.0,
}
DEFAULTS = {
    "arrival_pressure_bara": 70.0,
    "second_stage_pressure_bara": 20.0,
    "oil_heater_temperature_C": 60.0,
    "trunkline_id_m": 0.30,
    "choke_W1": 1.0, "choke_W2": 1.0, "choke_W3": 1.0, "choke_W4": 1.0,
}
BOUNDS = {
    "arrival_pressure_bara": (25.0, 95.0),
    "second_stage_pressure_bara": (5.0, 25.0),
    "oil_heater_temperature_C": (40.0, 95.0),
    "trunkline_id_m": (0.25, 0.40),
    "choke_W1": (0.0, 1.0), "choke_W2": (0.0, 1.0), "choke_W3": (0.0, 1.0), "choke_W4": (0.0, 1.0),
}


def make_fluid(composition, temperature_C, pressure_bara):
    fluid = jneqsim.thermo.system.SystemSrkEos(273.15 + temperature_C, pressure_bara)
    for name, moles in composition.items():
        fluid.addComponent(name, moles)
    fluid.setMixingRule(2)
    fluid.setMultiPhaseCheck(True)
    return fluid


def build_network(x, fidelity="screening", max_iterations=100):
    net = LoopedPipeNetwork("tie-in subsea network")
    net.setFluidTemplate(make_fluid(TIE_IN_FLUID, BASIS["screening_temperature_C"], 250.0))
    net.addFixedPressureSinkNode("host", float(x["arrival_pressure_bara"]))
    for node in ("T1", "T2", "PLEM", "riserbase"):
        net.addJunctionNode(node)
    model = LoopedPipeNetwork.TubingModel.BEGGS_BRILL
    for name, template, p_res, pi in WELLS:
        net.addSourceNode(name + "_res", p_res, 0.0)
        net.addJunctionNode(name + "_bh")
        net.addJunctionNode(name + "_wh")
        net.addWellIPR(name + "_res", name + "_bh", name + "_ipr", pi, False)
        net.addTubing(name + "_bh", name + "_wh", name + "_tubing",
                      BASIS["well_depth_m"], BASIS["tubing_id_m"], 90.0, model)
        net.addChoke(name + "_wh", template, name + "_choke",
                     BASIS["choke_coefficient"], float(x["choke_" + name]))
    net.addMultiphasePipe("T1", "PLEM", "FL1", BASIS["flowline_T1_PLEM_m"], BASIS["flowline_id_m"])
    net.addMultiphasePipe("T2", "PLEM", "FL2", BASIS["flowline_T2_PLEM_m"], BASIS["flowline_id_m"])
    net.addMultiphasePipe("PLEM", "riserbase", "FL3", BASIS["trunkline_m"], float(x["trunkline_id_m"]))
    net.addTubing("riserbase", "host", "riser", BASIS["riser_m"], BASIS["riser_id_m"], 90.0, model)
    net.setSolverType(LoopedPipeNetwork.SolverType.NEWTON_RAPHSON)
    net.setTolerance(500.0)
    net.setMaxIterations(int(max_iterations))
    if fidelity == "verification":
        # Compositional mixing from the reservoir temperature, with heat loss to the sea from the
        # flowlines and riser. The well tubing is adiabatic.
        net.setCompositionalHydraulicsEnabled(True)
        net.setThermalHydraulicsEnabled(True)
        for pipe in ("FL1", "FL2", "FL3", "riser"):
            net.getPipe(pipe).setOverallHeatTransferCoeff(BASIS["flowline_U_W_per_m2K"])
            net.getPipe(pipe).setAmbientTemperature(273.15 + BASIS["seabed_temperature_C"])
        for name, _, p_res, _ in WELLS:
            net.setNodeFluid(name + "_res",
                             make_fluid(TIE_IN_FLUID, BASIS["reservoir_temperature_C"], p_res))
    else:
        for node in list(net.getNodeNames()):
            net.getNode(node).setTemperature(273.15 + BASIS["screening_temperature_C"])
    return net


def run_network(x, fidelity="screening", max_iterations=100):
    net = build_network(x, fidelity, max_iterations)
    net.run()
    rates = {name: float(net.getPipeFlowRate(name + "_ipr")) for name, *_ in WELLS}
    arrival_T = BASIS["screening_temperature_C"]
    if fidelity == "verification":
        arrival_T = float(net.getNodeFluid("host").getTemperature()) - 273.15
    return {
        "converged": bool(net.isConverged()),
        "iterations": int(net.getIterationCount()),
        "well_rate_kg_per_h": rates,
        "tie_in_rate_kg_per_h": sum(rates.values()),
        "backflowing_wells": [w for w, q in rates.items() if q < -1.0],
        "wellhead_pressure_bara": {n: float(net.getNodePressure(n + "_wh")) for n, *_ in WELLS},
        "template_pressure_bara": {t: float(net.getNodePressure(t)) for t in ("T1", "T2")},
        "riserbase_pressure_bara": float(net.getNodePressure("riserbase")),
        "arrival_temperature_C": arrival_T,
    }


def _compress(process, name, feed, pressure_bara):
    comp = _equipment.compressor.Compressor(name, feed)
    comp.setOutletPressure(float(pressure_bara), "bara")
    comp.setPolytropicEfficiency(BASIS["polytropic_efficiency"])
    comp.setUsePolytropicCalc(True)
    cooler = _equipment.heatexchanger.Cooler(name + " aftercooler", comp.getOutletStream())
    cooler.setOutTemperature(273.15 + BASIS["cooler_temperature_C"])
    scrubber = _equipment.separator.Separator(name + " discharge scrubber", cooler.getOutletStream())
    for unit in (comp, cooler, scrubber):
        process.add(unit)
    return comp, scrubber.getGasOutStream()


def run_host(x, tie_in_kg_per_h, arrival_temperature_C):
    """Three-stage separation with recompression and gas export. Scrubber liquids are not recycled."""
    p1 = float(x["arrival_pressure_bara"])
    p2 = float(x["second_stage_pressure_bara"])
    p3 = BASIS["third_stage_pressure_bara"]
    process = jneqsim.process.processmodel.ProcessSystem()
    Stream = _equipment.stream.Stream
    host = Stream("existing host production",
                  make_fluid(HOST_FLUID, BASIS["host_feed_temperature_C"], p1))
    host.setFlowRate(BASIS["host_feed_kg_per_h"], "kg/hr")
    process.add(host)
    mixer = _equipment.mixer.Mixer("inlet manifold")
    mixer.addStream(host)
    if tie_in_kg_per_h > 1.0:
        tie = Stream("tie-in arrival", make_fluid(TIE_IN_FLUID, arrival_temperature_C, p1))
        tie.setFlowRate(float(tie_in_kg_per_h), "kg/hr")
        process.add(tie)
        mixer.addStream(tie)
    process.add(mixer)
    sep1 = _equipment.separator.ThreePhaseSeparator("inlet separator", mixer.getOutletStream())
    process.add(sep1)
    valve1 = _equipment.valve.ThrottlingValve("first-stage oil valve", sep1.getOilOutStream())
    valve1.setOutletPressure(p2, "bara")
    process.add(valve1)
    heater = _equipment.heatexchanger.Heater("oil heater", valve1.getOutletStream())
    heater.setOutTemperature(273.15 + float(x["oil_heater_temperature_C"]))
    process.add(heater)
    sep2 = _equipment.separator.ThreePhaseSeparator("second-stage separator", heater.getOutletStream())
    process.add(sep2)
    valve2 = _equipment.valve.ThrottlingValve("second-stage oil valve", sep2.getOilOutStream())
    valve2.setOutletPressure(p3, "bara")
    process.add(valve2)
    sep3 = _equipment.separator.ThreePhaseSeparator("third-stage separator", valve2.getOutletStream())
    process.add(sep3)
    lp_comp, lp_gas = _compress(process, "LP recompressor", sep3.getGasOutStream(), p2)
    mp_mix = _equipment.mixer.Mixer("MP gas mixer")
    mp_mix.addStream(sep2.getGasOutStream())
    mp_mix.addStream(lp_gas)
    process.add(mp_mix)
    mp_comp, mp_gas = _compress(process, "MP recompressor", mp_mix.getOutletStream(), p1)
    hp_mix = _equipment.mixer.Mixer("HP gas mixer")
    hp_mix.addStream(sep1.getGasOutStream())
    hp_mix.addStream(mp_gas)
    process.add(hp_mix)
    hp_cooler = _equipment.heatexchanger.Cooler("export suction cooler", hp_mix.getOutletStream())
    hp_cooler.setOutTemperature(273.15 + BASIS["cooler_temperature_C"])
    process.add(hp_cooler)
    hp_scrubber = _equipment.separator.Separator("export suction scrubber", hp_cooler.getOutletStream())
    process.add(hp_scrubber)
    export_comp, export_gas = _compress(process, "export compressor",
                                        hp_scrubber.getGasOutStream(), BASIS["export_gas_pressure_bara"])
    process.run()
    if float(heater.getDuty()) < 0.0:
        # A heater cannot cool. Below the valve outlet temperature the heater is off.
        heater.setOutTemperature(float(valve1.getOutletStream().getTemperature("K")))
        process.run()

    oil = sep3.getOilOutStream()
    stock_tank = oil.getFluid().clone()
    stock_tank.setTemperature(288.15)
    stock_tank.setPressure(1.01325)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(stock_tank).TPflash()
    stock_tank.initProperties()
    oil_density = float(stock_tank.getPhase("oil").getDensity("kg/m3"))
    gas1 = sep1.getGasOutStream()
    gas1.getFluid().initProperties()
    liquid1 = sep1.getOilOutStream()
    liquid1.getFluid().initProperties()
    rho_g = float(gas1.getFluid().getDensity("kg/m3"))
    rho_l = float(liquid1.getFluid().getDensity("kg/m3"))
    area = 3.141592653589793 / 4.0 * BASIS["inlet_separator_id_m"] ** 2
    velocity = float(gas1.getFlowRate("m3/hr")) / 3600.0 / (area * BASIS["inlet_separator_gas_area_fraction"])
    k_factor = velocity * (rho_g / (rho_l - rho_g)) ** 0.5
    return {
        # Mass rate over the stock-tank oil density at 15 C and 1.01325 bara.
        "export_oil_Sm3_per_d": float(oil.getFlowRate("kg/hr")) * 24.0 / oil_density,
        "export_oil_kg_per_h": float(oil.getFlowRate("kg/hr")),
        "export_gas_MSm3_per_d": float(export_gas.getFlowRate("MSm3/day")),
        "export_oil_rvp_bara": float(oil.getRVP(37.8, "C", "bara")),
        "export_compressor_power_MW": float(export_comp.getPower("MW")),
        "recompression_power_MW": float(lp_comp.getPower("MW")) + float(mp_comp.getPower("MW")),
        "inlet_separator_K_m_per_s": k_factor,
        "oil_heater_duty_MW": max(0.0, float(heater.getDuty()) / 1.0e6),
        "second_stage_temperature_C": float(sep2.getOilOutStream().getTemperature("C")),
    }


def constraints(result):
    """Utilisation of each host limit. Above 1.0 is a violation."""
    return {key: result[key] / limit for key, limit in LIMITS.items()}


def evaluate(decisions=None, fidelity="screening", max_iterations=100):
    """Run one design. Returns a JSON-serialisable record with status feasible, infeasible or unknown."""
    x = dict(DEFAULTS)
    x.update(decisions or {})
    for key, (low, high) in BOUNDS.items():
        if not low <= x[key] <= high:
            raise ValueError(f"{key}={x[key]} outside [{low}, {high}]")
    start = time.time()
    record = {"decisions": x, "fidelity": fidelity}
    try:
        network = run_network(x, fidelity, max_iterations)
        record["network"] = network
        if not network["converged"] or network["backflowing_wells"]:
            # An unconverged network is not evidence about the design.
            record["status"] = "unknown"
            record["reason"] = ("backflow in " + ",".join(network["backflowing_wells"])
                                if network["backflowing_wells"] else "network not converged")
        else:
            host = run_host(x, network["tie_in_rate_kg_per_h"], network["arrival_temperature_C"])
            record["host"] = host
            record["utilisation"] = constraints(host)
            violated = sorted(k for k, u in record["utilisation"].items() if u > 1.0)
            record["violated"] = violated
            record["status"] = "infeasible" if violated else "feasible"
    except Exception as error:  # a JVM exception from one unit
        record["status"] = "unknown"
        record["reason"] = "exception: " + str(error)[:200]
    record["runtime_s"] = round(time.time() - start, 1)
    return record


if __name__ == "__main__":
    import sys

    decisions = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
    fidelity = sys.argv[2] if len(sys.argv) > 2 else "screening"
    print(json.dumps(evaluate(decisions, fidelity), indent=2))
