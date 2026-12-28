"""Prepare, capture, check or independently rerun the fixed public methane/water case via local MCP."""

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
from flash import WHEEL_JAR_SHA256, lab_temperature
from local_first import MCP_REQUIRED, direct_lab, lab_allowed
from mcp_session import (
    PROFILES,
    RELEASE,
    SHA256,
    WHEEL_RELEASE,
    OfflineRunnerMissing,
    direct_solve_failed,
    launch_profile,
    load_record,
    resolve_jar,
    validate_arguments,
    verified,
)
from orchestrate import REFS, plan
from water_lab import material_balance

# Case 01 uses this resolved system for every MCP flash in the sweep.
MCP_MODEL = "CPAs-SRK-EOS-statoil"
MCP_RULE = "CLASSIC_TX_CPA"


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


def direct_contract(case):
    """Use the same fixed inputs without claiming a server call or MCP verdict."""
    source = dict(case)
    del source["runner_sha256"], source["tool"]
    source.update(
        engine=WHEEL_RELEASE,
        route="local-jpype",
        loaded_runtime_sha256=WHEEL_JAR_SHA256,
        fallback_reason="offline runner absent",
        solver_settings="SystemSrkCPAstatoil, rule 10, multiphase TPflash",
    )
    return source


def physical_result(row):
    """Only state, phase split and closure are comparable across these routes."""
    return {
        "temperature_K": row["temperature_K"],
        "pressure_bara": row["pressure_bara"],
        "feed_mole_fraction": row["feed_mole_fraction"],
        "phases": [
            {key: phase[key] for key in ("phase", "mole_fraction", "composition")}
            for phase in sorted(row["phases"], key=lambda p: p["phase"] != "gas")
        ],
        "component_residual_mol_per_mol_feed": material_balance(row),
    }


def direct_results(case):
    rows = []
    for request in case["requests"]:
        attempt = direct_lab(request, case["fallback_reason"])
        result = attempt["result"]
        if not (
            attempt["route"] == case["route"]
            and result["loaded_runtime_sha256"] == case["loaded_runtime_sha256"]
            and result["neqsim_python_version"] == case["engine"]
            and result["eos"] == "SRK-CPA (Statoil)"
            and result["mixing_rule"] == 10
            and result["temperature_K"] == request["temperature"]
        ):
            raise ValueError("Unexpected direct flash basis")
        # direct_lab already checked balance and fugacity. No MCP status exists.
        rows.append(physical_result(result))
    return rows


def compare_replay(results, saved, from_jpype):
    if from_jpype:
        if any(r["warnings"] or r["applicability_warnings"] for r in results):
            raise ValueError("Review MCP warnings before accepting direct parity")
        results = [physical_result(row) for row in results]
    compare(results, saved)


def quantity(entry, unit):
    if entry["unit"] != unit or isinstance(entry["value"], bool):
        raise ValueError(f"Expected numeric value in {unit}")
    value = float(entry["value"])
    if not math.isfinite(value):
        raise ValueError("Nonfinite value")
    return value


def extract(response, request):
    payloads = mcp_stdio.checked_payloads(response)
    records = [p for p in payloads or [] if isinstance(p, dict)]
    if not records:
        raise ValueError("MCP rejected or failed the flash")
    payload = records[0]
    # The SDK may expose both text and structured replies. The runner also
    # echoes the flash and fluid outside data. Never pick a favorable copy.
    if (
        any(direct_solve_failed(p) or p != payload for p in records)
        or payload.get("tool") != "runFlash"
        or any(
            key in payload and payload[key] != payload["data"][key]
            for key in ("flash", "fluid")
        )
    ):
        raise ValueError("Inconsistent flash response or solver provenance")
    origin = payload["provenance"]
    flash = payload["data"]["flash"]
    fluid = payload["data"]["fluid"]
    conditions = fluid["conditions"]
    overall = conditions["overall"]
    model = overall["fluid model"]["value"]
    if not (
        payload["status"] == "success"
        and payload["qualityGate"]["verdict"] == "passed"
        and origin.get("model") == request["eos"]
        and origin.get("thermodynamicModel") == request["eos"]
        and origin["mixingRule"] == MCP_RULE
        and model == MCP_MODEL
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
            {
                "phase": name,
                "mole_fraction": amount / total,
                "composition": composition(name),
            }
        )
    result = {
        "temperature_K": request["temperature"],
        "pressure_bara": request["pressure"],
        "feed_mole_fraction": feed,
        "phases": phases,
        "model": model,
        "mixing_rule": origin["mixingRule"],
        "status": payload["status"],
        "converged": origin["converged"],
        "quality_gate": payload["qualityGate"]["verdict"],
        "warnings": payload.get("warnings", []),
        "applicability_warnings": origin.get("applicabilityWarnings", []),
    }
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
        for i, (a, b) in enumerate(zip(actual, saved, strict=True)):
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


# Fixed public inputs for case 01. A host may expose only skills/neqsim.
# Never walk a workspace or accept filenames from the transferred request.
CASE_FILES = (
    "SKILL.md",
    "references/catalog.tsv", "references/methane-water.json",
    "references/public-pack.json", "references/session.json",
    "references/sources.json", "references/workflows.json",
    "scripts/catalog.py", "scripts/flash.py", "scripts/local_first.py",
    "scripts/mcp_session.py", "scripts/mcp_stdio.py", "scripts/orchestrate.py",
    "scripts/replay_water.py", "scripts/route.py", "scripts/water_lab.py",
    "scripts/workflow_read.py", "scripts/workflow_receipt.py", "scripts/workflow_registry.py",
)
BOUND_SCHEMA = "neqsim.wet-gas.request.v3"


def case_hashes(skill):
    """Read only regular files inside this skill. Do not import the candidate."""
    root = skill.resolve()
    hashes = {}
    for name in CASE_FILES:
        path = root / name
        try:
            if path.resolve() != path or not path.is_file():
                continue
            with path.open("rb") as stream:
                data = stream.read(1024 * 1024 + 1)
            if len(data) <= 1024 * 1024:
                hashes[name] = hashlib.sha256(data).hexdigest()
        except (OSError, RuntimeError):
            continue
    return hashes


def session_digest(candidate=None):
    """Compare the public case files. The evaluator supplies the trusted build."""
    reference = case_hashes(REFS.parent)
    actual = reference if candidate is None else case_hashes(candidate)
    changed = [
        name for name in CASE_FILES
        if name not in reference or actual.get(name) != reference[name]
    ]
    if changed:
        raise ValueError("Missing or different case 01 session files: " + ", ".join(changed))
    manifest = json.dumps(reference, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(manifest).hexdigest()


def request_bytes(case, trial, profile=None, session_sha256=None):
    """Canonical public inputs only. No runtime lookup or tool invocation."""
    validate_trial(trial)
    if trial is None:
        raise ValueError("Preparing or using a request requires --trial")
    if case["route"] != "local-stdio" or case["plugin_version"] == "standalone":
        raise ValueError("Use a packaged session and local MCP for a prepared request")
    plan = {
        "schema": "neqsim.wet-gas.request.v1",
        "status": "unexecuted",
        "trial": trial,
        "planned_case": case,
    }
    if profile:
        plan["schema"] = "neqsim.wet-gas.request.v2"
        plan["required_profile"] = profile
    if session_sha256:
        plan["schema"] = BOUND_SCHEMA
        plan["session_sha256"] = session_sha256
    return (json.dumps(plan, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def prepare(path, trial, *, bind_session=False):
    profile = launch_profile()
    session = session_digest() if bind_session else None
    raw = request_bytes(contract(), trial, profile, session)
    with path.open("xb") as stream:
        stream.write(raw)
    return {
        "operation": "prepared",
        **({"session_sha256": session} if session else {}),
        **({"required_profile": profile} if profile else {}),
        "status": "unexecuted",
        "trial": trial,
        "request_sha256": hashlib.sha256(raw).hexdigest(),
    }


def check_request(case, trial, path, digest, *, check_only=False):
    """Match only locally generated plans. Never set a mode from a file."""
    if path is None and digest is None:
        return None, None
    if path is None or digest is None:
        raise ValueError("Supply both --request and --request-sha256")
    # Keep legacy requests byte-compatible. Compare only canonical plans
    # generated locally, including the local file digest for a bound trial.
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Public request exceeds 64 KiB")
    session = session_digest() if BOUND_SCHEMA.encode() in raw else None
    plans = {request_bytes(case, trial, mode, session): mode for mode in (None, *PROFILES)}
    if raw not in plans:
        raise ValueError("Request differs from the local case, trial or session files")
    actual = hashlib.sha256(raw).hexdigest()
    if actual != digest.lower():
        raise ValueError("Request SHA-256 mismatch")
    required = plans[raw]
    if required and not check_only and launch_profile() != required:
        raise ValueError("Prepared request requires matching local MCP profile")
    return actual, required


def check_session_profile(session, required):
    """Check the actual connection again in case settings changed since preflight."""
    if required and session.verified_profile != required:
        raise ValueError("Prepared request requires matching verified MCP profile")
    return session.verified_profile


def read_replay(replay, case, expected_sha256=None, trial=None, *, request_digest=None):
    """Validate a retrieved attachment before either launcher resolves Java."""
    validate_trial(trial)
    direct = case["route"] == "local-jpype"
    if direct and trial is None:
        raise ValueError("Direct replay requires --trial and --sha256")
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
        raise TypeError("Expected a public case object")
    # Never trust a trial ID supplied only by the downloaded file.
    if (trial is not None or "trial" in saved) and (
        trial is None or saved.pop("trial", None) != trial
    ):
        raise ValueError("Missing or mismatched trial ID")
    if request_digest is not None:
        if saved.pop("request_sha256", None) != request_digest:
            raise ValueError("Result does not match the prepared request")
    elif "request_sha256" in saved:
        raise ValueError("Prepared result requires --request and --request-sha256")
    if set(saved) != {"case", "results"} or saved["case"] != case:
        raise ValueError("Incompatible public case, version or source pins")
    if not isinstance(saved["results"], list) or len(saved["results"]) != len(
        case["requests"]
    ):
        raise ValueError("Incomplete temperature sweep")
    for index, (row, request) in enumerate(zip(saved["results"], case["requests"], strict=True)):
        # The sender copies this setpoint from the request. It is not a
        # calculated value and must not use the phase-result tolerance.
        if row["temperature_K"] != request["temperature"]:
            if direct:
                raise ValueError("Incorrect direct replay temperature")
            raise ValueError(f"Numerical mismatch at results[{index}].temperature_K")
        if not isinstance(row["phases"], list):
            raise TypeError("Expected a list of saved phases")
        row["phases"].sort(key=lambda phase: phase["phase"] != "gas")
        # Both routes represent two *present* phases. A zero-flow phase
        # can pass normalization and component closure with a feed-like gas.
        if any(phase["mole_fraction"] <= 0 for phase in row["phases"]):
            raise ValueError("Expected two positive phase fractions")
        expected = physical_result(row)
        # These residuals are derived from the very same serialized numbers,
        # not from a second solve. Allow roundoff in two products, their sum
        # and the subtraction on a one-mole feed basis (four unit-scale ulps).
        key = "component_residual_mol_per_mol_feed"
        for name, value in expected[key].items():
            if not math.isclose(
                value, row[key][name], abs_tol=4 * math.ulp(1.0), rel_tol=0
            ):
                raise ValueError(f"Numerical mismatch at results[{index}].{key}.{name}")
        if direct:
            compare(expected, row)
            continue
        if (
            row["status"] != "success"
            or row["converged"] is not True
            or row["quality_gate"] != "passed"
        ):
            raise ValueError("Rejected failed or unqualified saved flash")
        if row["model"] != MCP_MODEL or row["mixing_rule"] != MCP_RULE:
            raise ValueError("Unexpected saved model or mixing rule")
        if not all(
            isinstance(row[key], list) for key in ("warnings", "applicability_warnings")
        ):
            raise ValueError("Expected lists of saved warnings")

        # Only a fresh replay can verify the actual split and warning contents.
        expected.update(
            model=MCP_MODEL,
            mixing_rule=MCP_RULE,
            status="success",
            converged=True,
            quality_gate="passed",
            warnings=row["warnings"],
            applicability_warnings=row["applicability_warnings"],
        )
        compare(expected, row, f"results[{index}]")

    return saved["results"], digest


def runtime_identity(case, role):
    """Identify the validated source or the engine used for this calculation."""
    key = "loaded_runtime_sha256" if case["route"] == "local-jpype" else "runner_sha256"
    return {f"{role}_engine": case["engine"], f"{role}_jar_sha256": case[key]}


def attachment_receipt(source, digest, trial, request_digest):
    """Call only after read_replay, which requires the original SHA for a trial."""
    if trial is None:
        raise ValueError("--check requires --trial and --sha256")
    receipt = {
        "operation": "attachment_checked",
        "executed": False,
        "replayed": False,
        **runtime_identity(source, "source"),
        "source_route": source["route"],
        "artifact_sha256": digest,
        "trial": trial,
        "trial_checked": True,
        "request_checked": request_digest is not None,
    }
    if request_digest:
        receipt["request_sha256"] = request_digest
    return receipt


def run(
    output,
    replay,
    expected_sha256=None,
    trial=None,
    *,
    check_only=False,
    allow_offline_jpype=False,
    from_jpype=False,
    request_path=None,
    request_sha256=None,
):
    case = contract()
    if allow_offline_jpype and (not output or replay or not trial):
        raise ValueError("--allow-offline-jpype requires --capture and --trial")
    if check_only and not replay:
        raise ValueError("--check requires a result file")
    if from_jpype and not replay:
        raise ValueError("--from-jpype requires --verify or --check")
    source = direct_contract(case) if from_jpype else case
    request_digest, required = check_request(
        source, trial, request_path, request_sha256, check_only=check_only
    )
    if request_digest and allow_offline_jpype:
        raise ValueError("Prepared requests require local MCP")
    if replay:
        saved, digest = read_replay(
            replay, source, expected_sha256, trial, request_digest=request_digest
        )
        if check_only:
            return attachment_receipt(source, digest, trial, request_digest), None
    else:
        validate_trial(trial)
        if output.exists():
            raise FileExistsError(output)

    try:
        jar = resolve_jar()
    except OfflineRunnerMissing as exc:
        # This exception is raised only before startup. Never retry a tool call,
        # discovery failure, policy refusal or integrity failure via JPype.
        if not allow_offline_jpype:
            raise
        if not lab_allowed():
            raise OfflineRunnerMissing(f"{exc}. {MCP_REQUIRED}") from exc
        started = perf_counter()
        source = direct_contract(case)
        results = direct_results(source)
        tool_count = None
        profile = None
    else:
        java = shutil.which("java")
        if not java or not verified(jar):
            raise ValueError(
                "Qualification requires Java and the pinned release runner"
            )
        started = perf_counter()
        results = []
        with mcp_stdio.start(java, jar=jar) as session:
            profile = check_session_profile(session, required)
            tools = session.tools()
            tool_count = len(tools)
            if "runFlash" not in tools:
                raise ValueError("runFlash unavailable or restricted")
            for request in case["requests"]:
                response = mcp_stdio.invoke(session, "runFlash", request)
                results.append(extract(response, request))
    if replay:
        compare_replay(results, saved, from_jpype)
    else:
        record = {"case": source, "results": results}
        if trial is not None:
            record["trial"] = trial
        if request_digest:
            record["request_sha256"] = request_digest
        encoded = json.dumps(record, indent=2, allow_nan=False)
        raw = (encoded + "\n").encode("utf-8")
        with output.open("xb") as stream:
            stream.write(raw)
        digest = hashlib.sha256(raw).hexdigest()
    receipt = {
        "operation": "verified" if replay else "captured",
        "route": case["route"] if replay else source["route"],
        "source_route": source["route"],
        **runtime_identity(source, "source"),
        **runtime_identity(case if replay else source, "execution"),
        "fallback_reason": source.get("fallback_reason"),
        "artifact_sha256": digest,
        "transfer_checked": expected_sha256 is not None,
        "trial": trial,
        "trial_checked": replay is not None and trial is not None,
        "runner_peak_rss_bytes": (runner_peak_rss_bytes() if tool_count else None),
        "tools": tool_count,
        "elapsed_s": perf_counter() - started,
        "wet_gas_water_ppm_mol": [
            r["phases"][0]["composition"]["water"] * 1e6 for r in results
        ],
    }
    if profile:
        receipt["verified_profile"] = profile
    if request_digest:
        receipt["request_sha256"] = request_digest
        receipt["request_checked"] = True
    return receipt, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--new-trial",
        action="store_true",
        help="generate a public ID before requesting a capture",
    )
    parser.add_argument(
        "--trial", help="independently supplied trial ID for this transfer"
    )
    mode.add_argument(
        "--prepare", type=Path, help="write unexecuted public inputs only"
    )
    mode.add_argument(
        "--check-install", type=Path, metavar="SKILL",
        help="compare case 01 files with a local skills/neqsim directory without executing it",
    )
    parser.add_argument(
        "--bind-session", action="store_true",
        help="require the same case 01 files throughout a prepared trial",
    )
    parser.add_argument(
        "--request", type=Path, help="original unexecuted case 01 request"
    )
    parser.add_argument("--request-sha256", help="digest issued at preparation")
    mode.add_argument("--capture", type=Path, help="new public JSON result file")
    mode.add_argument(
        "--check", type=Path, help="check a retrieved trial file without running a solver"
    )
    mode.add_argument("--verify", type=Path, help="rerun and compare a retrieved file")
    parser.add_argument(
        "--sha256", help="expected file digest from the capture receipt"
    )
    parser.add_argument(
        "--allow-offline-jpype",
        action="store_true",
        help="allow a tagged capture with the pinned wheel only when the offline runner is absent",
    )
    parser.add_argument(
        "--from-jpype",
        action="store_true",
        help="expect a tagged direct capture for checking or MCP verification",
    )
    args = parser.parse_args()
    if args.bind_session and not args.prepare:
        parser.error("--bind-session requires --prepare")
    if args.check_install and args.trial is not None:
        parser.error("--check-install cannot take --trial")
    if (args.new_trial or args.prepare or args.check_install) and (
        args.allow_offline_jpype
        or args.from_jpype
        or args.request is not None
        or args.request_sha256 is not None
    ):
        parser.error("Request and execution options require --capture, --verify or --check")
    if args.sha256 is not None and not (args.verify or args.check):
        parser.error("--sha256 requires --verify or --check")
    if args.new_trial:
        if args.trial is not None:
            parser.error("--new-trial cannot take --trial")
        print(secrets.token_hex(16))
        sys.exit(0)
    try:
        if args.check_install:
            print(json.dumps({
                "operation": "case_files_matched", "executed": False,
                "session_sha256": session_digest(args.check_install),
            }))
            sys.exit(0)
        if args.prepare:
            print(json.dumps(prepare(args.prepare, args.trial, bind_session=args.bind_session)))
            sys.exit(0)
        receipt, _ = run(
            args.capture,
            args.verify or args.check,
            args.sha256,
            args.trial,
            check_only=args.check is not None,
            allow_offline_jpype=args.allow_offline_jpype,
            from_jpype=args.from_jpype,
            request_path=args.request,
            request_sha256=args.request_sha256,
        )
        print(json.dumps(receipt))
    except (
        ValueError,
        ImportError,
        OSError,
        RuntimeError,
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
    ) as exc:
        parser.exit(1, f"Qualification failed: {exc}\n")
