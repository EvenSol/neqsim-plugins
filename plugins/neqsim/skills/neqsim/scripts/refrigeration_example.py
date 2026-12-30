"""Run the native refrigeration example only on a compatible selected MCP runner.

The model, thermodynamics, coupling and results are computed by NeqSim.
This host adapter discovers the schema on the same session as the calculation;
it never changes the requested runner or substitutes a manual-loop model.
"""

import argparse
import json
from pathlib import Path
import shutil
import sys

from mcp_session import load_record
from mcp_stdio import checked_payloads, invoke, start
from runner_modes import activate


EXAMPLE = Path(__file__).resolve().parents[1] / "references/native-refrigeration-cascade.json"


def response_record(response, operation):
    """Do not accept an MCP error, failed quality gate, or contradictory copies."""
    payloads = checked_payloads(response)
    records = [value for value in payloads or [] if isinstance(value, dict)]
    if not records or any(value != records[0] for value in records[1:]):
        raise RuntimeError(f"{operation} failed or returned an ambiguous result")
    return records[0]


def run_example(session, definition):
    """Discover, preflight and run the native JSON on one local MCP session."""
    required = {"getSchema", "validateInput", "runProcess"}
    if not required.issubset(session.tools()):
        raise RuntimeError("Native refrigeration tools are not available on this runner")
    schema = response_record(
        invoke(session, "getSchema", {"toolName": "run_process", "schemaType": "input"}),
        "runProcess schema discovery",
    )
    if not isinstance(schema.get("x-refrigerationSystem"), dict):
        raise RuntimeError(
            "Native RefrigerationSystem JSON is unavailable on the selected runner. "
            "No calculation was dispatched. Keep the requested runner, or explicitly "
            "select a compatible development or released runner."
        )

    units = definition.get("process", [])
    if not isinstance(units, list) or not units or any(
        not isinstance(unit, dict) or unit.get("type") != "RefrigerationSystem"
        or not isinstance(unit.get("name"), str) for unit in units
    ):
        raise ValueError("This example accepts a process containing native refrigeration units only")
    encoded = json.dumps(definition, allow_nan=False)
    validation = response_record(
        invoke(session, "validateInput", {"inputJson": encoded}), "Native refrigeration preflight"
    )
    if validation.get("valid") is not True:
        raise RuntimeError("Native refrigeration preflight rejected the definition")

    result = response_record(
        invoke(session, "runProcess", {"processJson": encoded}), "Native refrigeration run"
    )
    gate = result.get("qualityGate")
    report = result.get("report")
    report_fields = {"designBasis", "results", "compressorStages", "condenserOutlet"}
    if (
        result.get("status") != "success"
        or not isinstance(gate, dict)
        or gate.get("verdict") != "passed"
        or not isinstance(report, dict)
        or not isinstance(result.get("processDefinition"), dict)
        or any(
            not isinstance(report.get(unit["name"]), dict)
            or not report_fields.issubset(report[unit["name"]])
            for unit in units
        )
    ):
        raise RuntimeError("Native refrigeration result is incomplete or did not pass the quality gate")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("stable", "development"))
    parser.add_argument("--input", type=Path, default=EXAMPLE, help="Native process JSON")
    args = parser.parse_args()
    definition = load_record(args.input.read_text(encoding="utf-8"))
    if not isinstance(definition, dict):
        raise ValueError("Expected a native process JSON object")
    java = shutil.which("java")
    if not java:
        raise FileNotFoundError("Java 21+ not found on PATH")
    activate(args.mode)
    with start(java) as session:
        result = run_example(session, definition)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"Native refrigeration example: {exc}", file=sys.stderr)
        sys.exit(1)
