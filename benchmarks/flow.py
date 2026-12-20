"""Exercise public NeqSim MCP calculations from the packed session."""

import argparse
import asyncio
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
GAS = {
    "methane": 0.85,
    "ethane": 0.08,
    "propane": 0.04,
    "n-butane": 0.02,
    "n-heptane": 0.01,
}


def compare_envelope(data, reference):
    """Check named branches and extrema for this fixed dry gas only."""
    if data["model"] != "SRK" or data["feed"] != {
        "basis": "mole_fraction",
        "components": GAS,
    }:
        raise ValueError("Unexpected phase envelope feed or model")
    points = data["envelope"]
    if len(points) != data["numberOfPoints"] or {p["branch"] for p in points} != {
        "bubble",
        "dew",
    }:
        raise ValueError("Incomplete phase envelope")
    actual = [(p["branch"], p) for p in points]
    for label in ("criticalPoint", "cricondenbar", "cricondentherm"):
        actual.append(
            (
                "criticalPoint1" if label == "criticalPoint" else label,
                data["criticalPoints"][label],
            )
        )
    peak_k = peak_bar = 0.0
    for (branch, point), (label, t, p) in zip(actual, reference, strict=True):
        kelvin, bara = point["temperature_K"], point["pressure_bara"]
        if branch != label or not (0 < kelvin < math.inf and 0 < bara < math.inf):
            raise ValueError("Invalid phase envelope branch or coordinate")
        # Absolute 1e-7 K and bara allow roundoff on the same JVM build,
        # well below the printed precision. This is an interface test only.
        if not math.isclose(
            kelvin - 273.15, point["temperature_C"], rel_tol=0, abs_tol=1e-7
        ):
            raise ValueError("Inconsistent temperature units")
        peak_k = max(peak_k, abs(kelvin - t))
        peak_bar = max(peak_bar, abs(bara - p))
    if peak_k > 1e-7 or peak_bar > 1e-7:
        raise ValueError("Envelope differs from direct Java")
    return {"points": len(points), "max_abs_K": peak_k, "max_abs_bara": peak_bar}


def direct_envelope(jar):
    from mcp_session import java_environment

    output = subprocess.check_output(
        [
            shutil.which("java") or "java",
            "-cp",
            jar,
            ROOT / "tests/EnvelopeReference.java",
        ],
        text=True,
        env=java_environment(),
        timeout=120,
    )
    return [
        (key, float(t), float(p))
        for line in output.splitlines()
        if line.startswith("PT ")
        for _, key, t, p in [line.split()]
    ]


HYDRATE_POINTS = [
    {"km": 0, "pressure_bara": 75, "temperature_C": 10},
    {"km": 2.5, "pressure_bara": 60, "temperature_C": 8},
    {"km": 5, "pressure_bara": 45, "temperature_C": 7},
]
HYDRATE_FEEDS = [
    {"methane": 0.90, "water": 0.10},
    {"methane": 0.891, "water": 0.099, "MEG": 0.010},
]


def direct_hydrates(jar):
    from mcp_session import java_environment

    output = subprocess.check_output(
        [
            shutil.which("java") or "java",
            "-cp",
            jar,
            ROOT / "tests/HydrateReference.java",
        ],
        text=True,
        env=java_environment(),
        timeout=120,
    )
    reference = {}
    for line in output.splitlines():
        if line.startswith("HYDRATE "):
            _, meg, p, t = line.split()
            key = (float(meg), float(p))
            if key in reference or not math.isfinite(float(t)):
                raise ValueError("Invalid direct hydrate reference")
            reference[key] = float(t)
    return reference


def compare_hydrates(profiles, reference):
    """Verify the six fixed states against a separate CPA invocation."""
    peak = 0.0
    margins = []
    for feed, data in zip(HYDRATE_FEEDS, profiles, strict=True):
        if data["unknownPointCount"] != 0 or data["totalPoints"] != len(HYDRATE_POINTS):
            raise ValueError("Incomplete hydrate profile")
        case = []
        for point, row in zip(HYDRATE_POINTS, data["profile"], strict=True):
            pressure = point["pressure_bara"]
            operating = point["temperature_C"]
            if (
                row["distance_km"],
                row["pressure_bara"],
                row["actualTemperature_C"],
            ) != (point["km"], pressure, operating):
                raise ValueError("Hydrate profile coordinate mismatch")
            boundary = row["hydrateTemperature_C"]
            expected = reference[feed.get("MEG", 0), pressure]
            # A same-release interface check, well below display resolution.
            # HydrateRiskMapper uses actual minus equilibrium despite the field name.
            if not math.isclose(boundary, expected, abs_tol=1e-7, rel_tol=0):
                raise ValueError("Hydrate temperature differs from direct CPA")
            margin = operating - boundary
            if not math.isclose(margin, row["subcooling_C"], abs_tol=1e-7, rel_tol=0):
                raise ValueError("Hydrate margin sign or value mismatch")
            case.append(margin)
            peak = max(peak, abs(boundary - expected))
        if not math.isclose(
            min(case), data["minimumSubcooling_C"], abs_tol=1e-7, rel_tol=0
        ):
            raise ValueError("Incorrect minimum hydrate margin")
        margins.append(case)
    depression = [b - a for a, b in zip(*margins, strict=True)]
    if not all(d > 0 for d in depression):
        raise ValueError("Expected a lower equilibrium temperature for this MEG feed")
    return {
        "max_abs_K": peak,
        "operating_minus_hydrate_K": margins,
        "depression_K": depression,
    }


async def study(scripts, series=None):
    sys.path.insert(0, str(scripts))
    from hydrate_data import compare_measurements
    from mcp_session import (
        RELEASE,
        SHA256,
        available_tools,
        check_flash_fields,
        open_session,
        resolve_jar,
        response_context,
        response_failed,
        validate_arguments,
        verified,
    )
    from mcp_stdio import client_version
    from orchestrate import plan
    from replay_water import runner_peak_rss_bytes

    jar = resolve_jar()
    if not verified(jar):
        raise ValueError("Expected pinned MCP runner")
    request = "Report the natural gas phase envelope with SRK for the specified five-component feed."
    results = {
        "release": RELEASE,
        "runner_sha256": SHA256,
        "plugin_version": client_version(),
        "phase_envelope_request": request,
        "phase_envelope_plan": plan(request),
        "runs": [],
    }
    started = perf_counter()
    async with open_session() as session:
        tools = await available_tools(session)
        results["startup_and_discovery_s"] = perf_counter() - started

        async def call(name, **args):
            if name not in tools:
                raise ValueError(f"Missing {name}")
            validate_arguments(name, args)
            check_flash_fields(name, args, tools[name])
            response = await session.call_tool(name, args)
            p = json.loads(response.content[0].text)
            if (
                response_failed(response, **response_context(name, args))
                or p["status"] != "success"
                or p["tool"] != name
                or p["provenance"]["converged"] is not True
                or p["qualityGate"]["verdict"] != "passed"
            ):
                raise ValueError(f"Review {name} result: {p}")
            results["runs"].append({"tool": name, "arguments": args, "response": p})
            return p["data"]

        before = perf_counter()
        envelope = await call("getPhaseEnvelope", components=json.dumps(GAS), eos="SRK")
        results["phase_envelope_call_s"] = perf_counter() - before
        provenance = results["runs"][0]["response"]["provenance"]
        if provenance["model"] != "SRK" or provenance["mixingRule"] != "CLASSIC":
            raise ValueError("Unexpected phase envelope provenance")

        base = {
            "components": GAS,
            "temperature_C": 35,
            "pressure_bara": 75.0,
            "model": "SRK",
        }
        hydrate = await call(
            "runFlowAssurance",
            flowAssuranceJson=json.dumps(
                {
                    **base,
                    "components": {"methane": 0.9, "water": 0.1},
                    "analysis": "hydrateRiskMap",
                }
            ),
        )
        assert hydrate["unknownPointCount"] == 0 and hydrate["totalPoints"] == 1
        h = hydrate["profile"][0]
        margin = 35 - h["hydrateTemperature_C"]
        assert h["pressure_bara"] == 75 and h["actualTemperature_C"] == 35
        assert abs(margin - h["subcooling_C"]) < 1e-7
        print("Methane/water T operating minus T hydrate (K)", margin)

        pipe = {
            "length_m": 5000.0,
            "diameter_m": 0.3,
            "elevation_m": 30.0,
            "numberOfIncrements": 20,
        }
        for solver in ("beggsBrill", "twoFluid"):
            data = await call(
                "runPipeline",
                pipelineJson=json.dumps(
                    {
                        **base,
                        "solver": solver,
                        "flowRate": {"value": 100000, "unit": "kg/hr"},
                        "pipe": pipe,
                    }
                ),
            )
            if solver == "twoFluid":
                profile = data["profile"]
                pos = profile["positionM"]
                assert len(pos) == len(profile["liquidHoldup"]) == 20
                assert all(0 <= v <= 1 for v in profile["liquidHoldup"])
                assert all(abs(x - (i + 0.5) * 250) < 1e-6 for i, x in enumerate(pos))
                volume = (
                    math.pi
                    * pipe["diameter_m"] ** 2
                    / 4
                    * 250
                    * sum(profile["liquidHoldup"])
                )
                assert math.isclose(volume, data["liquidInventoryM3"], rel_tol=1e-6)
                inlet, outlet, drop = (
                    data[k]
                    for k in (
                        "inletPressureBara",
                        "outletPressureBara",
                        "pressureDropBar",
                    )
                )
                print("Two-fluid simulation time (s)", data["simulationTimeSeconds"])
            else:
                inlet, outlet, drop = (
                    data[k]
                    for k in (
                        "inletPressure_bara",
                        "outletPressure_bara",
                        "pressureDrop_bara",
                    )
                )
                assert data["length_m"] == 5000 and data["diameter_m"] == 0.3
            assert (
                inlet == 75 and 0 < outlet < inlet and abs(inlet - outlet - drop) < 1e-7
            )
            print(solver, "outlet (bara)", outlet)
        question = "Screen hydrate margins with CPA for a 9:1 methane/water feed before and after adding MEG at 1 mol% of total feed."
        results["hydrate_request"] = question
        results["hydrate_plan"] = plan(question)
        profiles = []
        before = perf_counter()
        for feed in HYDRATE_FEEDS:
            spec = {
                "analysis": "hydrateRiskMap",
                "model": "CPA",
                "components": feed,
                "profilePoints": HYDRATE_POINTS,
            }
            profiles.append(
                await call("runFlowAssurance", flowAssuranceJson=json.dumps(spec))
            )
        results["hydrate_calls_s"] = perf_counter() - before
        if series is not None:
            before = perf_counter()
            measured = await compare_measurements(call, series)
            results["hydrate_measurements"] = measured
            results["hydrate_measurements_s"] = perf_counter() - before
            print(
                "Hydrate data (screening only), mean absolute error in K",
                [row["mean_absolute_error_K"] for row in measured["primary"]],
            )
            if "mean_signed_suppression_error_K" in measured["primary"][1]:
                print(
                    "MEG suppression, predicted minus reported (K)",
                    {
                        row["nominal_aqueous_MEG_mass_pct"]: row[
                            "mean_signed_suppression_error_K"
                        ]
                        for row in measured["primary"][1:]
                    },
                )
    # Read the high-water mark after the shared MCP process exits and
    # before launching the direct Java reference in its own JVM.
    results["flow_runner_peak_rss_bytes"] = runner_peak_rss_bytes()
    results["phase_envelope_comparison"] = compare_envelope(
        envelope, direct_envelope(jar)
    )
    print("SRK envelope vs direct Java", results["phase_envelope_comparison"])
    results["hydrate_comparison"] = compare_hydrates(profiles, direct_hydrates(jar))
    print("Hydrate profiles vs direct CPA", results["hydrate_comparison"])
    return results


if __name__ == "__main__":
    from hydrate_data import load_measurements

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument(
        "--hydrate-data",
        type=Path,
        help="Local Table 1 CSV with optional suppression_K (see benchmarks/README.md)",
    )
    args = parser.parse_args()
    series = load_measurements(args.hydrate_data) if args.hydrate_data else None
    with TemporaryDirectory() as tmp:
        with ZipFile(ROOT / "dist/neqsim.zip") as archive:
            archive.extractall(tmp)
        result = asyncio.run(study(Path(tmp) / "skills/neqsim/scripts", series))
        if args.output:
            with args.output.open("x", encoding="utf-8") as f:
                json.dump(result, f, indent=2, allow_nan=False)
