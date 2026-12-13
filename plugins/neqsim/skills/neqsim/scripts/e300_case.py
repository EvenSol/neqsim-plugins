"""Portable E300 feed flash or separator for the local NeqSim plugin."""

import argparse
import hashlib
import json
import math
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp_session import RELEASE, load_record

LIMIT = 2 * 1024 * 1024


def read(path):
    with path.open("rb") as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("Input exceeds 2 MiB")
    return data


def parse(data):
    text = data.decode("utf-8-sig")
    if not text.lstrip().startswith("<"):
        return load_record(text)
    if "<!" in text or "<?" in text:
        raise ValueError("Use plain XML without declarations or directives")
    root = ET.fromstring(text)
    if root.tag != "simulation" or len(root) or (root.text or "").strip():
        raise ValueError("Expected one empty simulation element with attributes")
    return root.attrib


def quantity(value, units):
    if not isinstance(value, str):
        raise ValueError("Expected a number and unit")
    parts = value.split()
    if len(parts) != 2 or parts[1] not in units:
        raise ValueError(f"Expected one of {list(units)} in {value!r}")
    number = float(parts[0]) + units[parts[1]]
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"Nonpositive absolute quantity or nonfinite value {value!r}")
    return number


def definition(case, path):
    if not isinstance(case, dict) or set(case) not in (
        {"temperature", "pressure"},
        {"temperature", "pressure", "flowRate", "separator"},
    ):
        raise ValueError(
            "Supply temperature and pressure, plus optional flowRate and a separator name"
        )
    fluid = {
        "e300FilePath": str(path),
        "temperature": quantity(
            case["temperature"], {"K": 0, "C": 273.15, "°C": 273.15}
        ),
        "pressure": quantity(case["pressure"], {"bara": 0}),
    }
    feed = {"type": "Stream", "name": "feed"}
    units = [feed]
    if "flowRate" in case:
        rate = quantity(case["flowRate"], {"kg/hr": 0, "kg/h": 0})
        feed["properties"] = {"flowRate": [rate, "kg/hr"]}
        name = case["separator"]
        if (
            not isinstance(name, str)
            or not name.strip()
            or name.strip().lower() == "feed"
        ):
            raise ValueError("Give the separator a distinct name")
        units.append({"type": "Separator", "name": name, "inlet": "feed"})
    return {"fluid": fluid, "process": units}


def pack(case, data):
    definition(case, "fluid.e300")
    text = data.decode("ascii")
    if not text.strip() or "\x00" in text or re.search(r"\bINCLUDE\b", text, re.I):
        raise ValueError("Supply a nonempty standalone ASCII E300 deck without INCLUDE")
    return {
        "format": "neqsim.e300-case/1",
        "release": RELEASE,
        "case": case,
        "sha256": hashlib.sha256(data).hexdigest(),
        "e300": text,
    }


def replay(record, call):
    if not isinstance(record, dict) or not isinstance(record.get("e300"), str):
        raise ValueError("Missing embedded E300 text")
    data = record["e300"].encode("ascii")
    if pack(record.get("case"), data) != record:
        raise ValueError("Check case format, plugin release, fields and E300 checksum")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp).resolve() / "fluid.e300"
        path.write_bytes(data)
        return call("runProcess", {"processJson": definition(record["case"], path)})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    save = commands.add_parser("save")
    save.add_argument("spec", type=Path)
    save.add_argument("fluid", type=Path)
    save.add_argument("output", type=Path)
    commands.add_parser("run").add_argument("project", type=Path)
    args = cli.parse_args()
    if args.action == "save":
        record = pack(parse(read(args.spec)), read(args.fluid))
        encoded = json.dumps(record, indent=2).encode() + b"\n"
        if len(encoded) > LIMIT:
            raise ValueError("Packed case exceeds 2 MiB")
        with args.output.open("xb") as stream:
            stream.write(encoded)
        return 0

    from mcp_stdio import call, engineering_failed

    response = replay(load_record(read(args.project).decode("utf-8")), call)
    print(json.dumps(response))
    return int(engineering_failed(response))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, ET.ParseError, RuntimeError) as exc:
        sys.exit(str(exc))
