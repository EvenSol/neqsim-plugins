"""Persist a verified portable E300 case through NeqSim manageModel projects."""

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

# Hosts using python -P omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import e300_case
from mcp_session import load_record, open_session

FORMAT = "neqsim.model-project/1"


def _json_response(result):
    """Return one unambiguous JSON object from an MCP SDK or test response."""
    if hasattr(result, "model_dump"):
        result = result.model_dump(mode="json", by_alias=True, exclude_none=True)
    if not isinstance(result, dict):
        raise TypeError("MCP returned a non-object response")
    structured = result.get("structuredContent")
    texts = []
    for item in result.get("content", []):
        if isinstance(item, dict) and item.get("type") == "text":
            texts.append(load_record(item.get("text", "")))
    if structured is not None and texts and any(item != structured for item in texts):
        raise ValueError("MCP text and structured responses differ")
    response = structured if structured is not None else (texts[0] if texts else result)
    if not isinstance(response, dict):
        raise TypeError("MCP response payload is not an object")
    return response


def _payload(result):
    response = _json_response(result)
    data = response.get("data", response)
    if not isinstance(data, dict):
        raise TypeError("MCP response data is not an object")
    status = response.get("status", data.get("status"))
    if status != "success":
        code = response.get("code", data.get("code", "MCP_ERROR"))
        message = response.get("message", data.get("message", "manageModel failed"))
        raise RuntimeError(f"{code}: {message}")
    return data


async def _manage(session, request):
    return _payload(
        await session.call_tool("manageModel", {"modelJson": json.dumps(request)})
    )


def validate_receipt(receipt):
    """Validate the portable, non-secret durable-project receipt."""
    required = {
        "format",
        "projectId",
        "projectRevision",
        "definitionSha256",
        "portableCaseSha256",
        "name",
        "version",
        "e300Sha256",
    }
    if not isinstance(receipt, dict) or set(receipt) != required:
        raise ValueError("Invalid model-project receipt fields")
    if receipt["format"] != FORMAT:
        raise ValueError("Unsupported model-project receipt format")
    if (
        not isinstance(receipt["projectId"], str)
        or not isinstance(receipt["projectRevision"], int)
        or receipt["projectRevision"] < 1
        or any(
            not isinstance(receipt[key], str) or not receipt[key]
            for key in ("definitionSha256", "portableCaseSha256", "name", "version")
        )
        or not isinstance(receipt["e300Sha256"], dict)
    ):
        raise ValueError("Invalid model-project receipt values")
    for digest in (
        receipt["definitionSha256"],
        receipt["portableCaseSha256"],
        *receipt["e300Sha256"].values(),
    ):
        if not isinstance(digest, str) or len(digest) != 64 or any(
            char not in "0123456789abcdef" for char in digest
        ):
            raise ValueError("Receipt requires lowercase SHA-256 digests")
    return receipt


async def save_project(session, record, case_bytes, name, version, previous=None):
    """Register verified embedded E300 data and append one immutable project revision."""
    data, bindings = e300_case.verified_assets(record)
    model = e300_case.embedded_definition(record["case"], data, bindings)
    registered = await _manage(
        session,
        {
            "action": "register",
            "name": name,
            "version": version,
            "processJson": model,
        },
    )
    model_id = registered.get("modelId")
    revision = registered.get("revision")
    if not isinstance(model_id, str) or not model_id.startswith("model_") or revision != 1:
        raise ValueError("manageModel register returned an invalid handle")
    request = {"action": "saveProject", "modelId": model_id, "baseRevision": 1}
    if previous is not None:
        previous = validate_receipt(previous)
        request.update(
            projectId=previous["projectId"],
            projectRevision=previous["projectRevision"],
        )
    saved = await _manage(session, request)
    receipt = {
        "format": FORMAT,
        "projectId": saved.get("projectId"),
        "projectRevision": saved.get("projectRevision"),
        "definitionSha256": saved.get("definitionSha256"),
        "portableCaseSha256": hashlib.sha256(case_bytes).hexdigest(),
        "name": name,
        "version": version,
        "e300Sha256": {"default": record["sha256"]},
    }
    receipt["e300Sha256"].update(
        {alias: asset["sha256"] for alias, asset in record.get("fluids", {}).items()}
    )
    return validate_receipt(receipt)


async def open_project(session, receipt):
    """Open a durable revision and run its canonical model without resending it."""
    receipt = validate_receipt(receipt)
    opened = await _manage(
        session,
        {
            "action": "openProject",
            "projectId": receipt["projectId"],
            "projectRevision": receipt["projectRevision"],
        },
    )
    if opened.get("definitionSha256") != receipt["definitionSha256"]:
        raise ValueError("Opened project checksum differs from the receipt")
    model_id = opened.get("modelId")
    if not isinstance(model_id, str) or not model_id.startswith("model_"):
        raise ValueError("openProject returned an invalid working handle")
    return _json_response(await session.call_tool("runProcess", {"processJson": model_id}))


async def run(args):
    """Execute one CLI operation in one local MCP session."""
    async with open_session() as session:
        if args.action == "list":
            print(json.dumps(await _manage(session, {"action": "listProjects"})))
            return
        raw = args.input.read_bytes()
        document = load_record(raw.decode("utf-8"))
        if args.action == "open":
            print(json.dumps(await open_project(session, document)))
            return
        previous = None
        if args.append:
            previous = load_record(args.append.read_text(encoding="utf-8"))
        receipt = await save_project(
            session, document, raw, args.name, args.version, previous
        )
        e300_case.write_new(
            args.output, json.dumps(receipt, indent=2).encode("utf-8") + b"\n"
        )
        print(json.dumps(receipt))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    save = commands.add_parser("save", help="persist a portable E300 case")
    save.add_argument("input", type=Path)
    save.add_argument("output", type=Path)
    save.add_argument("--name", required=True)
    save.add_argument("--version", required=True)
    save.add_argument("--append", type=Path, help="append after this receipt")
    opened = commands.add_parser("open", help="open and run a saved revision")
    opened.add_argument("input", type=Path)
    commands.add_parser("list", help="list durable project heads for this caller")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
