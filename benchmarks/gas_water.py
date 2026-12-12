"""Measure wet gas water accuracy using the two extracted plugin archives."""

import argparse
import json
import math
import shutil
import sys
from importlib.metadata import version
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
DOI = "10.1021/je049615s"
# Chapoy et al., Table 5, binary section only. K, MPa, measured y_water x 10^4.
BINARY = (
    (277.8, 0.491, 17.3),
    (277.8, 1.081, 8.3),
    (277.8, 2.196, 4.36),
    (277.8, 3.136, 3.21),
    (279.3, 1.178, 8.61),
    (282.9, 0.493, 26.4),
    (282.9, 0.688, 18.3),
    (283.0, 1.081, 12.2),
    (282.9, 1.458, 9.26),
    (283.0, 2.822, 5.3),
    (283.0, 4.374, 3.13),
    (287.7, 0.993, 18.5),
    (287.7, 1.985, 9.33),
    (287.7, 2.393, 7.75),
    (292.7, 0.976, 25.2),
    (292.7, 2.690, 9.26),
    (292.7, 2.735, 9.08),
    (292.7, 3.667, 7.03),
    (297.6, 1.008, 31),
    (297.5, 2.342, 14.4),
    (297.9, 3.675, 10),
    (297.6, 3.865, 8.76),
)
# Published comparison models' reported mean and largest absolute % errors.
MEAN_TARGET = 3.1
MAX_TARGET = 8.6


def measured_points():
    from thermoml_experimental_data import DataPoint, pressure_to_bara

    return [
        DataPoint(
            doi=DOI,
            dataset=5,
            components=("methane", "water"),
            property_name="Water mole fraction in wet gas",
            unit="mol/mol",
            phase="Gas",
            value=y * 1e-4,
            uncertainty=None,  # Detector calibration is not combined uncertainty.
            temperature_k=t,
            pressure_bara=round(pressure_to_bara(p, "MPa"), 2),
            mole_fractions={},  # The synthetic feed is a model input.
            other={},
        )
        for t, p, y in BINARY
    ]


def key(point):
    return point.temperature_k, point.pressure_bara


def score_points(points, predictions):
    from thermoml_experimental_data import compare_points

    if (
        len(points) != len(BINARY)
        or len(predictions) != len(points)
        or set(predictions) != set(map(key, points))
    ):
        raise ValueError("Expected one prediction per measured state")
    if any(not 0 < y < 1 for y in predictions.values()):
        raise ValueError("Invalid gas water mole fraction")
    score = compare_points(
        points, lambda pt: predictions[key(pt)], tolerance_pct=MEAN_TARGET
    )
    if score.n_skipped or score.n_points != len(points):
        raise ValueError("Incomplete experimental comparison")
    data = score.to_dict()
    data["mean_only_status"] = data.pop("status")
    data["worst_point"] = max(data["rows"], key=lambda row: abs(row["deviation_pct"]))
    data["maximum_target_pct"] = MAX_TARGET
    data["meets_both_targets"] = (
        score.aad_pct <= MEAN_TARGET and score.max_abs_pct <= MAX_TARGET
    )
    return data


def direct_check(row):
    """Compare both phases with a separate direct Java flash via JPype."""
    from neqsim import jneqsim

    fluid = jneqsim.thermo.system.SystemSrkCPAstatoil(
        row["temperature_K"], row["pressure_bara"]
    )
    for component, amount in row["feed_mole_fraction"].items():
        fluid.addComponent(component, amount)
    fluid.setMixingRule(10)
    fluid.setMultiPhaseCheck(True)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(fluid).TPflash()
    fluid.init(1)
    phases = {
        str(p.getPhaseTypeName()): p
        for p in (fluid.getPhase(i) for i in range(fluid.getNumberOfPhases()))
    }
    if fluid.getNumberOfPhases() != 2 or set(phases) != {"gas", "aqueous"}:
        raise ValueError("Unexpected direct API phases")
    differences = []
    for phase in row["phases"]:
        ref = phases[phase["phase"]]
        differences.append(abs(ref.getBeta() - phase["mole_fraction"]))
        for name, x in phase["composition"].items():
            differences.append(abs(ref.getComponent(name).getx() - x))
    if not all(d <= 1e-8 for d in differences):
        raise ValueError("MCP and direct Java disagree")
    gaps = []
    for name in row["feed_mole_fraction"]:
        components = [phase.getComponent(name) for phase in phases.values()]
        a, b = [c.getx() * c.getFugacityCoefficient() for c in components]
        if not (
            math.isfinite(a)
            and math.isfinite(b)
            and a > 0
            and b > 0
            and math.isclose(a, b, rel_tol=1e-5)
        ):
            raise ValueError("Direct flash violates phase equilibrium")
        gaps.append(abs(a - b) / max(a, b))
    return max(differences), max(gaps)


def water(row):
    return next(p["composition"]["water"] for p in row["phases"] if p["phase"] == "gas")


def run(root):
    from mcp_stdio import invoke, start, verified, resolve_jar
    from replay_water import contract, extract, runner_peak_rss_bytes

    case = contract()
    if json.loads((root / "sources.json").read_text()) != case["source_revisions"]:
        raise ValueError("Session and public packs use different pins")
    base = case["requests"][0]
    if (
        base["temperatureUnit"] != "K"
        or base["pressureUnit"] != "bara"
        or base["eos"] != "CPA"
        or base["flashType"] != "TP"
    ):
        raise ValueError("Unsupported case basis")
    jar = resolve_jar()
    java = shutil.which("java")
    if not java or not verified(jar) or version("neqsim") != case["engine"]:
        raise ValueError("Need the pinned local runner and matching NeqSim wheel")
    points = measured_points()
    # Additional instrument sensitivity trials stay outside the experimental score.
    corners = list(product((282.98, 283.02), (43.73, 43.75)))
    rows = {}
    started = perf_counter()
    with start(java, jar=jar) as session:
        if "runFlash" not in session.tools():
            raise ValueError("runFlash unavailable")
        for t, p in [*map(key, points), *corners]:
            request = dict(base, temperature=t, pressure=p)
            row = extract(invoke(session, "runFlash", request), request)
            if row["warnings"] or row["applicability_warnings"]:
                raise ValueError(f"Review warnings at {t} K and {p} bara")
            rows[t, p] = row
    elapsed = perf_counter() - started
    peak = runner_peak_rss_bytes()
    parity, fugacity = zip(*(direct_check(row) for row in rows.values()))
    predictions = {key(pt): water(rows[key(pt)]) for pt in points}
    data = score_points(points, predictions)
    data["instrument_sensitivity"] = [
        {"T_K": t, "P_bara": p, "wet_water_ppm_mol": 1e6 * water(rows[t, p])}
        for t, p in corners
    ]
    data.update(
        engine=case["engine"],
        source_revisions=case["source_revisions"],
        runner_sha256=case["runner_sha256"],
        route=case["route"],
        model=rows[key(points[0])]["model"],
        mixing_rule=rows[key(points[0])]["mixing_rule"],
        plugin_version=case["plugin_version"],
        tool=case["tool"],
        flash_type=base["flashType"],
        experiment="Chapoy et al. (2005), Table 5, binary methane + water",
        combined_uncertainty="Unavailable for gas mole fraction",
        warning_count=sum(
            len(r["warnings"]) + len(r["applicability_warnings"]) for r in rows.values()
        ),
        converged_flashes=len(rows),
        feed_mole_fraction=json.loads(base["components"]),
        max_phase_difference=max(parity),
        max_relative_fugacity_gap=max(fugacity),
        max_abs_component_residual=max(
            abs(v)
            for row in rows.values()
            for v in row["component_residual_mol_per_mol_feed"].values()
        ),
        mcp_elapsed_s=elapsed,
        runner_peak_rss_bytes=peak,
    )
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument(
        "--require-targets",
        action="store_true",
        help="exit 2 after reporting if either published comparison target is missed",
    )
    args = parser.parse_args()
    if args.output and args.output.exists():
        raise SystemExit("Use a new file")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with ZipFile(ROOT / "dist/neqsim.zip") as bundle:
            bundle.extractall(root / "session")
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as bundle:
            bundle.extractall(root)
        sys.path[:0] = [
            str(root / "session/skills/neqsim/scripts"),
            str(root / "neqsim-community/skills/neqsim-thermoml-experimental-data/src"),
        ]
        data = run(root)
        encoded = json.dumps(data, allow_nan=False)
        if args.output:
            with args.output.open("x", encoding="utf-8") as stream:
                stream.write(encoded + "\n")
        print(encoded)
        if not data["meets_both_targets"]:
            print(
                "Gas water comparison missed a target. See the experimental residuals.",
                file=sys.stderr,
            )
            if args.require_targets:
                raise SystemExit(2)


if __name__ == "__main__":
    main()
