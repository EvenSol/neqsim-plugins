"""Capture or independently rerun the fixed public methane/water case via local MCP."""

import argparse
import hashlib
import json
import math
import re
import secrets
import shutil
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mcp_stdio
from flash import lab_temperature
from mcp_session import (
    RELEASE,
    SHA256,
    load_record,
    resolve_jar,
    validate_arguments,
    verified,
)
from orchestrate import REFS, plan
from water_lab import material_balance


def contract():
    fixture = load_record((REFS / "methane-water.json").read_text(encoding="utf-8"))
    validate_arguments("runFlash", fixture)
    lab_temperature(fixture)
    return {
        "schema": "neqsim.wet-gas.v1",
        "plugin_version": mcp_stdio.client_version(),
        "source_revisions": load_record(
            (REFS / "sources.json").read_text(encoding="utf-8")
        ),
        "workflow": plan("pvt flash"),
        "engine": RELEASE,
        "runner_sha256": SHA256,
        "route": "local-stdio",
        "tool": "runFlash",
        "composition_basis": "mole fraction",
        "solver_settings": "pinned runner defaults",
        "requests": [{**fixture, "temperature": 273.15 + c} for c in (20, 25, 30)],
    }


def quantity(entry, unit):
    if entry["unit"] != unit or isinstance(entry["value"], bool):
        raise ValueError(f"Expected numeric value in {unit}")
    value = float(entry["value"])
    if not math.isfinite(value):
        raise ValueError("Nonfinite value")
    return value


def extract(response, request):
    if mcp_stdio.engineering_failed(response):
        raise ValueError("MCP rejected or failed the flash")
    payload = load_record(response["content"][0]["text"])
    origin = payload["provenance"]
    flash = payload["data"]["flash"]
    fluid = payload["data"]["fluid"]
    conditions = fluid["conditions"]
    overall = conditions["overall"]
    model = overall["fluid model"]["value"]
    if not (
        payload["status"] == "success"
        and payload["qualityGate"]["verdict"] == "passed"
        and origin["converged"] is True
        and origin["mixingRule"] == "CLASSIC_TX_CPA"
        and model == "CPAs-SRK-EOS-statoil"
        and flash["model"] == request["eos"]
        and flash["flashType"] == request["flashType"]
        and sorted(flash["phases"]) == ["aqueous", "gas"]
        and flash["numberOfPhases"] == 2
        and abs(quantity(overall["temperature"], "C") + 273.15 - request["temperature"])
        < 1e-8
        and quantity(overall["pressure"], "bara") == request["pressure"]
    ):
        raise ValueError("Unexpected flash status, conditions, model or phases")

    def composition(phase):
        return {
            k: quantity(v, "mole fraction")
            for k, v in fluid["composition"][phase].items()
        }

    feed = composition("overall")
    requested = request["components"]
    if feed != (load_record(requested) if isinstance(requested, str) else requested):
        raise ValueError("Returned feed differs from request")
    total = quantity(overall["molar flow"], "mole/hr")
    if total <= 0:
        raise ValueError("Invalid total flow")
    phases = []
    for name in ("gas", "aqueous"):
        amount = quantity(conditions[name]["molar flow"], "mole/hr")
        if amount <= 0:
            raise ValueError("Expected two positive phase flows")
        phases.append(
            dict(
                phase=name, mole_fraction=amount / total, composition=composition(name)
            )
        )
    result = dict(
        temperature_K=request["temperature"],
        pressure_bara=request["pressure"],
        feed_mole_fraction=feed,
        phases=phases,
        model=model,
        mixing_rule=origin["mixingRule"],
        status=payload["status"],
        converged=origin["converged"],
        quality_gate=payload["qualityGate"]["verdict"],
        warnings=payload.get("warnings", []),
        applicability_warnings=origin.get("applicabilityWarnings", []),
    )
    result["component_residual_mol_per_mol_feed"] = material_balance(
        result, pressure_bara=request["pressure"]
    )
    return result


def compare(actual, saved, path="results"):
    """Compare the complete schema. Tolerances apply only to numeric outputs."""
    if type(actual) is not type(saved):
        raise ValueError(f"Type mismatch at {path}")
    if isinstance(actual, dict):
        if actual.keys() != saved.keys():
            raise ValueError(f"Field mismatch at {path}")
        for key in actual:
            compare(actual[key], saved[key], f"{path}.{key}")
    elif isinstance(actual, list):
        if len(actual) != len(saved):
            raise ValueError(f"Length mismatch at {path}")
        for i, (a, b) in enumerate(zip(actual, saved)):
            compare(a, b, f"{path}[{i}]")
    elif isinstance(actual, float):
        if not math.isclose(actual, saved, abs_tol=1e-8, rel_tol=0):
            raise ValueError(f"Numerical mismatch at {path}")
    elif actual != saved:
        raise ValueError(f"Mismatch at {path}")


def runner_peak_rss_bytes():
    """In this Linux CLI the one waited-for child is the local Java runner."""
    if sys.platform != "linux":
        return None
    import resource

    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return peak * 1024 if peak else None


def validate_trial(trial):
    if trial is not None and not re.fullmatch("[0-9a-f]{32}", trial):
        raise ValueError("Expected a public trial ID from --new-trial")


def read_replay(replay, case, expected_sha256=None, trial=None):
    """Validate a retrieved attachment before either launcher resolves Java."""
    validate_trial(trial)
    if trial is not None and expected_sha256 is None:
        raise ValueError("Trial verification requires --sha256")
    # Hash and parse the same bytes, before any runner resolution or download.
    with replay.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Public case exceeds 64 KiB")
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256.lower():
        raise ValueError("Retrieved file SHA-256 mismatch")
    saved = load_record(raw.decode("utf-8"))
    if not isinstance(saved, dict):
        raise ValueError("Expected a public case object")
    # Never trust a trial ID supplied only by the downloaded file.
    if trial is not None or "trial" in saved:
        if trial is None or saved.pop("trial", None) != trial:
            raise ValueError("Missing or mismatched trial ID")
    if set(saved) != {"case", "results"} or saved["case"] != case:
        raise ValueError("Incompatible public case, version or source pins")
    if not isinstance(saved["results"], list) or len(saved["results"]) != len(
        case["requests"]
    ):
        raise ValueError("Incomplete temperature sweep")
    for row in saved["results"]:
        if (
            row["status"] != "success"
            or row["converged"] is not True
            or row["quality_gate"] != "passed"
        ):
            raise ValueError("Rejected failed or unqualified saved flash")
        material_balance(row)
        row["phases"].sort(key=lambda phase: phase["phase"] != "gas")

    return saved["results"], digest


def run(output, replay, expected_sha256=None, trial=None):
    case = contract()
    if replay:
        saved, digest = read_replay(replay, case, expected_sha256, trial)
    else:
        validate_trial(trial)
        if output.exists():
            raise FileExistsError(output)

    java = shutil.which("java")
    jar = resolve_jar()
    if not java or not verified(jar):
        raise ValueError("Qualification requires Java and the pinned release runner")
    started = perf_counter()
    results = []
    with mcp_stdio.start(java, jar=jar) as session:
        tools = session.tools()
        if "runFlash" not in tools:
            raise ValueError("runFlash unavailable or restricted")
        for request in case["requests"]:
            response = mcp_stdio.invoke(session, "runFlash", request)
            results.append(extract(response, request))
    if replay:
        compare(results, saved)
    else:
        record = {"case": case, "results": results}
        if trial is not None:
            record["trial"] = trial
        encoded = json.dumps(record, indent=2, allow_nan=False)
        raw = (encoded + "\n").encode("utf-8")
        with output.open("xb") as stream:
            stream.write(raw)
        digest = hashlib.sha256(raw).hexdigest()
    print(
        json.dumps(
            {
                "operation": "verified" if replay else "captured",
                "route": case["route"],
                "artifact_sha256": digest,
                "transfer_checked": expected_sha256 is not None,
                "trial": trial,
                "trial_checked": replay is not None and trial is not None,
                "runner_peak_rss_bytes": runner_peak_rss_bytes(),
                "tools": len(tools),
                "elapsed_s": perf_counter() - started,
                "wet_gas_water_ppm_mol": [
                    r["phases"][0]["composition"]["water"] * 1e6 for r in results
                ],
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--new-trial",
        action="store_true",
        help="generate a public ID before requesting a capture",
    )
    parser.add_argument(
        "--trial", help="independently supplied trial ID for this transfer"
    )
    mode.add_argument("--capture", type=Path, help="new public JSON result file")
    mode.add_argument("--verify", type=Path, help="rerun and compare a retrieved file")
    parser.add_argument(
        "--sha256", help="expected file digest from the capture receipt"
    )
    args = parser.parse_args()
    if args.sha256 is not None and not args.verify:
        parser.error("--sha256 requires --verify")
    if args.new_trial:
        if args.trial is not None:
            parser.error("--new-trial cannot take --trial")
        print(secrets.token_hex(16))
        sys.exit(0)
    try:
        run(args.capture, args.verify, args.sha256, args.trial)
    except (
        ValueError,
        OSError,
        RuntimeError,
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
    ) as exc:
        parser.exit(1, f"Qualification failed: {exc}\n")
