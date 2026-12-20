"""Capture, check or explicitly replay one completed local hydrate map."""

import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mcp_stdio as stdio
from mcp_session import (
    RELEASE,
    SHA256,
    check_flash_fields,
    load_record,
    resolve_jar,
    response_context,
    validate_arguments,
    verified,
)

TOOL = "runFlowAssurance"


def contract(raw):
    """Keep exact request bytes separate from the runner's normalized feed."""
    arguments = load_record(raw.decode("utf-8"))
    validate_arguments(TOOL, arguments)
    if set(arguments) != {"flowAssuranceJson"}:
        raise ValueError("Expected only flowAssuranceJson")
    spec = arguments["flowAssuranceJson"]
    if isinstance(spec, str):
        spec = load_record(spec)
    if spec.get("analysis") != "hydrateRiskMap" or not spec.get("model"):
        raise ValueError("Supply a hydrateRiskMap with an explicit model")
    version = stdio.client_version()
    if version == "standalone":
        raise ValueError("Use a packaged session for hydrate transfers")
    pins = Path(__file__).resolve().parent.parent / "references" / "sources.json"
    identity = {
        "schema": "neqsim.hydrate.transfer.v1",
        "tool": TOOL,
        "route": "local-stdio",
        "plugin_version": version,
        "source_revisions": load_record(pins.read_text(encoding="utf-8")),
        "release": RELEASE,
        "runner_sha256": SHA256,
        "request_sha256": hashlib.sha256(raw).hexdigest(),
    }
    return arguments, identity


def checked_result(response, arguments):
    payloads = stdio.checked_payloads(response, **response_context(TOOL, arguments))
    if payloads is None:
        raise ValueError(
            "Incomplete or failed hydrate response. Check feed, model, mixing rule and stations."
        )
    return next(p for p in payloads if isinstance(p, dict))


def execute(arguments):
    java = shutil.which("java")
    if not java:
        raise RuntimeError("Java 21+ not found on PATH")
    jar = resolve_jar()
    if not verified(jar):
        raise ValueError("Hydrate transfer requires the pinned runner")
    with stdio.start(java, jar=jar) as session:
        tools = session.tools()
        if TOOL not in tools:
            raise RuntimeError("Flow assurance tool unavailable or restricted")
        check_flash_fields(TOOL, arguments, tools[TOOL])
        return checked_result(stdio.invoke(session, TOOL, arguments), arguments)


def stable(payload):
    # Compare the complete MCP result including warnings and review flags.
    # Ignore only clock readings that necessarily vary across sessions.
    provenance = dict(payload["provenance"])
    provenance.pop("timestamp", None)
    provenance.pop("computationTimeMs", None)
    return stdio.chunk_bytes(dict(payload, provenance=provenance))


def transfer(raw, path, operation, digest=None, *, trial=None, request_sha256=None):
    if operation not in ("capture", "check", "replay"):
        raise ValueError("Unknown hydrate transfer operation")
    started = perf_counter()
    arguments, identity = contract(raw)
    # The evaluator holds both values separately from the attachment. Never
    # infer the trial from a received result or add it to the MCP arguments.
    if trial is not None or request_sha256 is not None:
        from replay_water import validate_trial

        if trial is None or request_sha256 is None:
            raise ValueError("Supply both --trial and --request-sha256")
        validate_trial(trial)
        if request_sha256.lower() != identity["request_sha256"]:
            raise ValueError("Original request SHA-256 mismatch")
        identity["trial"] = trial

    if operation == "capture":
        if path.exists() or path.is_symlink():
            raise FileExistsError(path)
        # Stage on the destination filesystem. Publish only after successful
        # shutdown and never replace a concurrently created attachment.
        with TemporaryDirectory(dir=path.parent) as tmp:
            staged = Path(tmp) / "map.json"
            result = execute(arguments)
            content = stdio.chunk_bytes({"identity": identity, "result": result})
            staged.write_bytes(content)
            os.link(staged, path)
        operation = "captured"
    else:
        content = path.read_bytes()
        if not digest or hashlib.sha256(content).hexdigest() != digest.lower():
            raise ValueError("Hydrate attachment SHA-256 mismatch")
        saved = load_record(content.decode("utf-8"))
        if (
            not isinstance(saved, dict)
            or set(saved) != {"identity", "result"}
            or saved["identity"] != identity
        ):
            raise ValueError("Original request, trial, release or source pins differ")
        result = checked_result({"structuredContent": saved["result"]}, arguments)
        if operation == "replay":
            # Only the separately supplied request is executable. Never read
            # input from the attachment, retry a failed call or change route.
            if stable(result) != stable(execute(arguments)):
                raise ValueError(
                    "Hydrate replay mismatch. Review the original request and result."
                )
            operation = "replayed"
        else:
            operation = "transfer_checked"
    return {
        "operation": operation,
        "executed": operation != "transfer_checked",
        "trial": trial,
        "trial_checked": trial is not None and operation != "captured",
        "elapsed_s": perf_counter() - started,
        "request_sha256": identity["request_sha256"],
        "artifact_sha256": hashlib.sha256(content).hexdigest(),
        "runner_sha256": SHA256,
        "points": result["data"]["totalPoints"],
        "engineeringReviewRequired": result["qualityGate"]["engineeringReviewRequired"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--request", type=Path, required=True, help="original local MCP arguments"
    )
    parser.add_argument("--sha256", help="sender's artifact_sha256")
    parser.add_argument("--trial", help="public ID supplied by the evaluator")
    parser.add_argument("--request-sha256", help="original digest from --new-trial")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument(
        "--new-trial",
        action="store_true",
        help="issue an ID and hash the request without Java",
    )
    modes.add_argument(
        "--capture", type=Path, help="run once and save a new result file"
    )
    modes.add_argument("--check", type=Path, help="check the transfer without Java")
    modes.add_argument(
        "--replay",
        type=Path,
        help="check and independently repeat the original request",
    )
    args = parser.parse_args()
    if args.new_trial:
        if any(x is not None for x in (args.trial, args.request_sha256, args.sha256)):
            parser.error("--new-trial cannot take an ID or digest")
        _, identity = contract(args.request.read_bytes())
        print(
            json.dumps(
                {
                    "operation": "trial_issued",
                    "executed": False,
                    "trial": secrets.token_hex(16),
                    "request_sha256": identity["request_sha256"],
                }
            )
        )
        return
    if args.capture and args.sha256 is not None:
        parser.error("--capture generates the digest")
    if not args.capture and not args.sha256:
        parser.error("--check and --replay require the sender's --sha256")
    operation = "capture" if args.capture else "replay" if args.replay else "check"
    receipt = transfer(
        args.request.read_bytes(),
        args.capture or args.check or args.replay,
        operation,
        args.sha256,
        trial=args.trial,
        request_sha256=args.request_sha256,
    )
    print(json.dumps(receipt, allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
    ) as exc:
        sys.exit(f"Hydrate transfer failed: {exc}")
