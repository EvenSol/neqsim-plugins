"""Capture or independently rerun the fixed public methane/water case via local MCP."""

import argparse
import json
import math
import shutil
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mcp_stdio
from mcp_session import RELEASE, SHA256, resolve_jar, verified
from orchestrate import REFS, plan
from water_lab import material_balance


def contract():
    fixture = json.loads((REFS / "methane-water.json").read_text(encoding="utf-8"))
    return {
        "schema": "neqsim.wet-gas.v1",
        "plugin_version": mcp_stdio.client_version(),
        "source_revisions": json.loads((REFS / "sources.json").read_text()),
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
    payload = json.loads(response["content"][0]["text"])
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
    if feed != json.loads(request["components"]):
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
    result["component_residual_mol_per_mol_feed"] = material_balance(result)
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


def run(output, replay):
    case = contract()
    if output and output.exists():
        raise FileExistsError(output)
    if replay:
        saved = json.loads(replay.read_text(encoding="utf-8"))
        if set(saved) != {"case", "results"} or saved["case"] != case:
            raise ValueError("Incompatible public case, version or source pins")
        if len(saved["results"]) != len(case["requests"]):
            raise ValueError("Incomplete temperature sweep")
        for row in saved["results"]:
            material_balance(row)
            row["phases"].sort(key=lambda phase: phase["phase"] != "gas")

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
        compare(results, saved["results"])
    else:
        encoded = json.dumps(
            {"case": case, "results": results}, indent=2, allow_nan=False
        )
        with output.open("x", encoding="utf-8") as stream:
            stream.write(encoded + "\n")
    print(
        json.dumps(
            {
                "operation": "verified" if replay else "captured",
                "route": case["route"],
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
    mode.add_argument("--capture", type=Path, help="new public JSON result file")
    mode.add_argument("--verify", type=Path, help="rerun and compare a retrieved file")
    args = parser.parse_args()
    try:
        run(args.capture, args.verify)
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, IndexError) as exc:
        parser.exit(1, f"Qualification failed: {exc}\n")
