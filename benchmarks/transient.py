"""Short two-fluid flow step using the direct API and accepted boundary fluxes."""

import json
import math
import sys
from pathlib import Path
from importlib.metadata import version

from flow import GAS
from neqsim import jneqsim as n
from jpype import JClass, JArray, JDouble


def run():
    uuid = JClass("java.util.UUID")
    total = n.process.equipment.pipeline.TwoFluidMassBalanceReport.Phase.TOTAL
    fluid = n.thermo.system.SystemSrkEos(308.15, 75.0)
    for name, z in GAS.items():
        fluid.addComponent(name, z)
    fluid.setMixingRule(2)
    feed = n.process.equipment.stream.Stream("Gas", fluid)
    feed.setFlowRate(100000.0, "kg/hr")
    feed.run()
    pipe = n.process.equipment.pipeline.TwoFluidPipe("Line", feed)
    pipe.setLength(5000.0)
    pipe.setDiameter(0.3)
    pipe.setNumberOfSections(20)
    pipe.setCellFaceElevationProfile(JArray(JDouble)([30 * i / 20 for i in range(21)]))
    pipe.run()
    if not pipe.isSteadyStateConverged():
        raise ValueError("Steady initialization failed")
    feed.setFlowRate(105000.0, "kg/hr")
    feed.run()
    pipe.setInletMassFlow(105000.0, "kg/hr")
    rows = []
    for i in range(10):
        pipe.runTransient(0.5, uuid.randomUUID())
        b = pipe.getLastMassBalanceReport()
        change = b.getFinalMassKg(total) - b.getInitialMassKg(total)
        flux = (
            b.getInletMassKg(total)
            - b.getOutletMassKg(total)
            + b.getSourceMassKg(total)
        )
        if (
            b.getAcceptedSubsteps() < 1
            or not math.isclose(pipe.getSimulationTime(), (i + 1) * 0.5, rel_tol=1e-12)
            or not math.isclose(b.getElapsedTimeSeconds(), 0.5, rel_tol=1e-12)
            or not math.isclose(b.getInletMassKg(total), 105000 / 7200, rel_tol=1e-8)
            or not abs(change - flux) < 1e-7
        ):
            raise ValueError("Incomplete time advance, inlet step or mass closure")
        rows.append(
            dict(
                time_s=pipe.getSimulationTime(),
                accepted=b.getAcceptedSubsteps(),
                elapsed_s=b.getElapsedTimeSeconds(),
                change_kg=change,
                net_flux_and_sources_kg=flux,
                inlet_kg=b.getInletMassKg(total),
                outlet_kg=b.getOutletMassKg(total),
                residual_kg=change - flux,
            )
        )
    return dict(neqsim=version("neqsim"), gas=GAS, steps=rows)


if __name__ == "__main__":
    record = run()
    if len(sys.argv) > 1:
        with Path(sys.argv[1]).open("x", encoding="utf-8") as f:
            json.dump(record, f, indent=2, allow_nan=False)
    print(
        "Peak absolute interval imbalance (kg)",
        max(abs(r["residual_kg"]) for r in record["steps"]),
    )
