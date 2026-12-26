"""Measure wet gas water accuracy using the two extracted plugin archives."""

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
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


def reference_route(engine):
    """Select once before starting the study. Never retry a failed call."""
    from mcp_session import WHEEL_RELEASE

    try:
        wheel = version("neqsim")
    except PackageNotFoundError:
        return "runner-java"
    if wheel == engine:
        return "wheel-jpype"
    if wheel == WHEEL_RELEASE:
        # The pinned wheel is another release than the server. Check the server
        # against its own JAR, not against a different engine.
        return "runner-java"
    raise ValueError("Installed NeqSim wheel differs from the pinned engine")


def jpype_phases(row):
    from flash import verified_engine

    jneqsim = verified_engine()
    fluid = jneqsim.thermo.system.SystemSrkCPAstatoil(
        row["temperature_K"], row["pressure_bara"]
    )
    for component, amount in row["feed_mole_fraction"].items():
        fluid.addComponent(component, amount)
    fluid.setMixingRule(10)
    fluid.setMultiPhaseCheck(True)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(fluid).TPflash()
    fluid.init(1)
    if fluid.getNumberOfPhases() != 2:
        raise ValueError("Unexpected direct API phase count")
    phases = {}
    for i in range(2):
        phase = fluid.getPhase(i)
        methane, water_component = (phase.getComponent(n) for n in ("methane", "water"))
        phases[str(phase.getPhaseTypeName())] = (
            phase.getBeta(),
            methane.getx(),
            water_component.getx(),
            methane.getFugacityCoefficient(),
            water_component.getFugacityCoefficient(),
        )
    return phases


def parse_states(lines, states):
    results = {state: {} for state in states}
    for line in lines:
        if not line.startswith("STATE\t"):
            continue
        _, t, p, phase, beta, xm, xw, fm, fw = line.split("\t")
        pair = (float(t), float(p))
        if pair not in results or phase in results[pair]:
            raise ValueError("Unexpected or duplicate direct Java state")
        results[pair][phase] = tuple(map(float, (beta, xm, xw, fm, fw)))
    if any(set(phases) != {"gas", "aqueous"} for phases in results.values()):
        raise ValueError("Incomplete direct Java batch")
    return results


def java_batch(java, jar, states):
    from mcp_session import java_environment

    source = ROOT / "tests/FlashReference.java"
    args = [str(value) for state in states for value in state]
    output = subprocess.check_output(
        [java, "-cp", jar, source, *args],
        env=java_environment(),
        text=True,
        timeout=120,
    )
    return parse_states(output.splitlines(), states)


def direct_check(row, phases):
    if set(phases) != {"gas", "aqueous"}:
        raise ValueError("Unexpected direct API phases")
    differences = []
    for phase in row["phases"]:
        beta, xm, xw, _, _ = phases[phase["phase"]]
        x = phase["composition"]
        differences.extend(
            (
                abs(beta - phase["mole_fraction"]),
                abs(xm - x["methane"]),
                abs(xw - x["water"]),
            )
        )
    if not all(d <= 1e-8 for d in differences):
        raise ValueError("MCP and direct Java disagree")
    gaps = []
    for i in (1, 2):
        # At common pressure compare x_i * phi_i across phases.
        a, b = [values[i] * values[i + 2] for values in phases.values()]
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
    if not java or not verified(jar):
        raise ValueError("Need the pinned local runner and Java")
    reference = reference_route(case["engine"])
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
    # Reaching this point requires every MCP call to have succeeded.
    direct = (
        java_batch(java, jar, rows)
        if reference == "runner-java"
        else {state: jpype_phases(row) for state, row in rows.items()}
    )
    parity, fugacity = zip(
        *(direct_check(row, direct[state]) for state, row in rows.items())
    )
    predictions = {key(pt): water(rows[key(pt)]) for pt in points}
    data = score_points(points, predictions)
    data["instrument_sensitivity"] = [
        {"T_K": t, "P_bara": p, "wet_water_ppm_mol": 1e6 * water(rows[t, p])}
        for t, p in corners
    ]
    data.update(
        schema="neqsim.gas-water.v1",
        reference_route=reference,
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


def check_observations(report):
    """Validate run-specific observations even when they can differ on replay."""
    elapsed = report.get("mcp_elapsed_s")
    if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed <= 0:
        raise ValueError("Invalid MCP elapsed time")
    peak = report["runner_peak_rss_bytes"]
    if peak is not None and (type(peak) is not int or peak <= 0):
        raise ValueError("Invalid runner peak RSS")
    for field, limit in (
        ("max_phase_difference", 1e-8),
        ("max_abs_component_residual", 1e-8),
        ("max_relative_fugacity_gap", 1e-5),
    ):
        value = report.get(field)
        if type(value) not in (int, float) or not 0 <= value <= limit:
            raise ValueError(f"Invalid numerical check: {field}")


def read_report(path, expected):
    """Check the retrieved bytes before resolving the runner. Never run saved inputs."""
    from mcp_session import load_record
    from replay_water import contract

    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Gas water report exceeds 64 KiB")
    if hashlib.sha256(raw).hexdigest() != expected.lower():
        raise ValueError("Report SHA-256 mismatch")
    report = load_record(raw.decode("utf-8"))
    case = contract()
    if not isinstance(report, dict) or report.get("schema") != "neqsim.gas-water.v1":
        raise ValueError("Unexpected report schema")
    for field in (
        "source_revisions",
        "runner_sha256",
        "engine",
        "plugin_version",
        "route",
        "tool",
    ):
        if report.get(field) != case[field]:
            raise ValueError(f"Incompatible report field: {field}")
    if report.get("reference_route") not in ("wheel-jpype", "runner-java"):
        raise ValueError("Unknown direct check")
    if (
        report.get("warning_count") != 0
        or report.get("converged_flashes") != len(BINARY) + 4
    ):
        raise ValueError("Incomplete or flagged study")
    check_observations(report)
    return report


def verify_report(data, saved):
    """The reference implementation and performance observations may differ."""
    from replay_water import compare

    def numerical(report):
        return {
            k: v
            for k, v in report.items()
            if k not in ("reference_route", "mcp_elapsed_s", "runner_peak_rss_bytes")
        }

    if data.keys() != saved.keys():
        raise ValueError("Unexpected report fields")
    compare(numerical(data), numerical(saved), "gas_water")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument(
        "--verify", type=Path, help="rerun and check a retrieved JSON report"
    )
    parser.add_argument(
        "--sha256", help="original SHA-256 supplied separately at capture"
    )
    parser.add_argument(
        "--require-targets",
        action="store_true",
        help="exit 2 after reporting if either published comparison target is missed",
    )
    args = parser.parse_args()
    if (args.verify is None) != (args.sha256 is None) or (args.output and args.verify):
        raise SystemExit("Use a new output path or --verify FILE --sha256 DIGEST")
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
        saved = read_report(args.verify, args.sha256) if args.verify else None
        data = run(root)
        check_observations(data)
        if saved is not None:
            verify_report(data, saved)
            print("Verified transfer and numerical replay", file=sys.stderr)
        encoded = json.dumps(data, allow_nan=False)
        if args.output:
            raw = (encoded + "\n").encode("utf-8")
            with args.output.open("xb") as stream:
                stream.write(raw)
            print(f"artifact_sha256={hashlib.sha256(raw).hexdigest()}", file=sys.stderr)
        print(encoded)
        if not data["meets_both_targets"]:
            print(
                "Gas water comparison missed a target. See the experimental residuals.",
                file=sys.stderr,
            )
            if args.require_targets:
                raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        OSError,
        RuntimeError,
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
        subprocess.SubprocessError,
    ) as exc:
        raise SystemExit(f"Study failed: {exc}") from exc
