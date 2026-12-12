"""Verify the installed session record through the separate public pack launcher."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def aqueous_screen(session, community, request):
    """Screen dissolved methane independently of the fixed replay at 40 bara."""
    from mcp_stdio import invoke
    from replay_water import extract

    sys.path.insert(0, str(community / "skills/neqsim-thermoml-experimental-data/src"))
    from thermoml_experimental_data import DataPoint, compare_points, pressure_to_bara

    # NIST ThermoML, DOI below, dataset 1, rows 9–14. See benchmarks/README.md.
    measured = (
        (3200, 0.0424),
        (4111, 0.0527),
        (4989, 0.0638),
        (6539, 0.0812),
        (8675, 0.0993),
        (10360, 0.1141),
    )
    assert request["temperature"] == 298.15 and request["temperatureUnit"] == "K"
    assert request["pressureUnit"] == "bara"
    points = [
        DataPoint(
            doi="10.1016/j.fluid.2015.03.041",
            dataset=1,
            components=("water", "methane"),
            property_name="Methane molality",
            unit="mol/kg",
            phase="Liquid",
            value=value,
            uncertainty=0.0043,
            temperature_k=298.15,
            # Integer kPa in the source means two decimal places in bara.
            pressure_bara=round(pressure_to_bara(kpa, "kPa"), 2),
            mole_fractions={},
            other={},
        )
        for kpa, value in measured
    ]

    def predict(point):
        args = dict(request, pressure=point.pressure_bara)
        result = extract(invoke(session, "runFlash", args), args)
        if result["warnings"] or result["applicability_warnings"]:
            raise AssertionError("Review solver warnings before scoring this point")
        phases = {p["phase"]: p["composition"] for p in result["phases"]}
        x = phases["aqueous"]
        # kg of water solvent per mol of water from pinned NeqSim COMP.csv.
        return x["methane"] / (x["water"] * 0.018015)

    # Evaluate first. A failed tool call must halt this benchmark rather
    # than being converted into a skipped point by the generic scorer.
    predictions = {point.pressure_bara: predict(point) for point in points}
    score = compare_points(points, lambda point: predictions[point.pressure_bara])
    assert score.n_points == len(measured) and score.n_skipped == 0
    print(json.dumps(score.to_dict(), allow_nan=False))
    assert score.fraction_within_uncertainty == 1.0
    # Deliberately substitute mol/g for mol/kg and require rejection.
    wrong = compare_points(
        points, lambda point: predictions[point.pressure_bara] / 1000
    )
    assert wrong.fraction_within_uncertainty == 0


def verify(session_root, record):
    # Run with python -I -S. Ambient installations must not mask missing files.
    sys.path.insert(0, str(session_root / "skills/neqsim/scripts"))
    from mcp_stdio import StdioSession, invoke, java_environment, resolve_jar, verified
    from replay_water import compare, contract, extract

    case = contract()
    assert record["case"] == case
    with TemporaryDirectory() as tmp:
        full = Path(tmp)
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as archive:
            archive.extractall(full)
        assert (
            json.loads((full / "sources.json").read_text()) == case["source_revisions"]
        )
        community = full / "neqsim-community"
        sys.path.insert(0, str(community / "skills/neqsim-fluid-quality-check/src"))
        from fluid_quality_check import FluidQualityChecker

        for path in (
            "agents/pvt-agent.md",
            "com.github.copilot/agents/pvt-agent.agent.md",
        ):
            assert "neqsim-fluid-quality-check" in (community / path).read_text(
                encoding="utf-8"
            )
        checker = FluidQualityChecker(required_components=("methane", "water"))
        assert checker.check(json.loads(case["requests"][0]["components"])).is_usable
        assert not checker.check({"methane": 0.9, "water": -0.1}).is_usable

        core = full / "neqsim"
        config = json.loads((core / "mcp.json").read_text())["mcpServers"]["neqsim"]
        assert config["command"] == "java" and config["type"] == "stdio"
        assert config["args"] == ["${PLUGIN_ROOT}/servers/NeqsimMcpLauncher.java"]
        jar = resolve_jar()
        assert verified(jar)
        env = java_environment()
        env.update(
            NEQSIM_MCP_JAR=str(jar), PLUGIN_ROOT=str(core), PATH=os.environ["PATH"]
        )
        command = ["java", str(core / "servers/NeqsimMcpLauncher.java")]
        with StdioSession(command, env) as session:
            assert "runFlash" in session.tools()
            results = [
                extract(invoke(session, "runFlash", request), request)
                for request in case["requests"]
            ]
            compare(results, record["results"])
            aqueous_screen(session, community, case["requests"][1])
        print("Public launcher and extracted community PVT workflow checks passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()))
