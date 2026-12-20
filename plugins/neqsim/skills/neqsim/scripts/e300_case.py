"""Portable E300 feed flash, separator or connected train for the local NeqSim plugin."""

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
    if (
        root.tag != "simulation"
        or (root.text or "").strip()
        or "process" in root.attrib
    ):
        raise ValueError(
            "Expected simulation attributes and optional equipment elements"
        )
    spec = dict(root.attrib)
    for unit in root:
        if unit.tag not in FIELDS:
            raise ValueError(f"Unsupported equipment {unit.tag}")
        if (
            len(unit)
            or (unit.text or "").strip()
            or (unit.tail or "").strip()
            or "type" in unit.attrib
        ):
            raise ValueError(f"Expected an empty equipment element at {unit.tag}")
        item = {"type": unit.tag, **unit.attrib}
        if unit.tag == "Mixer" and "inlets" in item:
            item["inlets"] = [name.strip() for name in item["inlets"].split(",")]
        spec.setdefault("process", []).append(item)
    return spec


def quantity(value, units):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a number and unit")
    parts = value.split()
    if len(parts) != 2 or parts[1] not in units:
        raise ValueError(f"Expected one of {list(units)} in {value!r}")
    number = float(parts[0]) + units[parts[1]]
    if not math.isfinite(number) or number <= 0:
        raise ValueError(f"Nonpositive absolute quantity or nonfinite value {value!r}")
    return number


# Restrict requests to known, typed process properties. In particular, a saved
# case must never choose a host file, change EOS, or bind an external file.
FIELDS = {
    "Stream": {"flowRate"},
    "Mixer": {"inlets"},
    "Separator": {"inlet"},
    "ThrottlingValve": {"inlet", "outletPressure"},
    "Heater": {"inlet", "outTemperature"},
    "Cooler": {"inlet", "outTemperature"},
    "Compressor": {"inlet", "outletPressure", "isentropicEfficiency"},
}


def process_units(items):
    """Compile a feed network in order and consume each material port once."""
    if not isinstance(items, list) or not items:
        raise ValueError("process must be a nonempty equipment list")
    names, available = set(), set()
    units = []
    for i, item in enumerate(items):
        label = f"process[{i}]"
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("type"), str)
            or not item["type"]
        ):
            raise ValueError(f"{label} requires a type")
        item = dict(item)
        kind = item["type"]
        if kind not in FIELDS:
            raise ValueError(f"{label} unsupported equipment {kind}")
        if i == 0 and kind != "Stream":
            raise ValueError(f"{label} must be a Stream")
        if kind in ("Heater", "Cooler"):
            if "outTemperature" in item and "outletTemperature" in item:
                raise ValueError(
                    f"{label} supplies both outTemperature and outletTemperature"
                )
            if "outletTemperature" in item:
                # Existing saved cases used outletTemperature. Normalize that alias
                # to the canonical JsonProcessBuilder/exporter field.
                item["outTemperature"] = item.pop("outletTemperature")
        expected = FIELDS[kind] | {"type", "name"}
        if kind == "Stream":
            expected |= item.keys() & {"fluidRef", "temperature", "pressure"}
        if set(item) != expected:
            raise ValueError(
                f"{label} missing {sorted(expected - item.keys())}, unexpected {sorted(item.keys() - expected)}"
            )
        name = item["name"]
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_ -]*", name)
            or name.endswith(" ")
        ):
            raise ValueError(f"{label} invalid equipment name")
        if name.casefold() in names or name.casefold() == "massbalanceevidence":
            raise ValueError(f"{label} duplicate or reserved name {name}")
        names.add(name.casefold())
        unit = {"type": kind, "name": name}
        if kind == "Stream":
            if "fluidRef" in item:
                validate_alias(item["fluidRef"])
                unit["fluidRef"] = item["fluidRef"]
        else:
            inlets = item["inlets"] if kind == "Mixer" else [item["inlet"]]
            if kind == "Mixer" and (not isinstance(inlets, list) or len(inlets) < 2):
                raise ValueError(f"{label}.inlets requires at least two material ports")
            for inlet in inlets:
                if not isinstance(inlet, str) or inlet not in available:
                    raise ValueError(
                        f"{label} unavailable or already connected inlet {inlet!r}"
                    )
                available.remove(inlet)
            if kind == "Mixer":
                unit["inlets"] = list(inlets)
            else:
                unit["inlet"] = inlets[0]
        if kind == "Separator":
            available.update((name + ".gas", name + ".liquid"))
        else:
            available.add(name if kind == "Stream" else name + ".out")
        props = {}
        for key in sorted(expected - {"type", "name", "inlet", "inlets", "fluidRef"}):
            value = item[key]
            try:
                if key == "flowRate":
                    props[key] = [quantity(value, {"kg/h": 0, "kg/hr": 0}), "kg/hr"]
                elif key in ("pressure", "outletPressure"):
                    props[key] = [quantity(value, {"bara": 0}), "bara"]
                elif key in ("temperature", "outTemperature"):
                    props[key] = [
                        quantity(value, {"C": 273.15, "°C": 273.15, "K": 0}),
                        "K",
                    ]
                elif key == "isentropicEfficiency":
                    if isinstance(value, bool) or not 0 < float(value) <= 1:
                        raise ValueError("expected fraction in (0, 1]")
                    props[key] = float(value)
            except (ValueError, TypeError, OverflowError) as exc:
                raise ValueError(f"{label}.{key} invalid {value!r}") from exc
        if props:
            unit["properties"] = props
        units.append(unit)
    return units


def validate_alias(alias):
    if (
        not isinstance(alias, str)
        or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", alias)
        or alias == "default"
    ):
        raise ValueError(
            "Use a lowercase fluid alias starting with a letter, except default"
        )


def definition(case, path, bindings=None):
    if not isinstance(case, dict) or set(case) not in (
        {"temperature", "pressure"},
        {"temperature", "pressure", "process"},
        {"temperature", "pressure", "flowRate", "separator"},
    ):
        raise ValueError(
            "Supply temperature and pressure, plus either process or both flowRate and separator"
        )
    fluid = {
        "e300FilePath": str(path),
        "temperature": quantity(
            case["temperature"], {"K": 0, "C": 273.15, "°C": 273.15}
        ),
        "pressure": quantity(case["pressure"], {"bara": 0}),
    }
    if "process" in case:
        units = process_units(case["process"])
        model = {"fluid": fluid, "process": units}
        refs = {unit["fluidRef"] for unit in units if "fluidRef" in unit}
        if bindings is not None:
            if refs != set(bindings):
                raise ValueError(
                    f"Unbound fluids {sorted(refs - set(bindings))}, unused bindings {sorted(set(bindings) - refs)}"
                )
            if bindings:
                model["fluids"] = {
                    alias: {**fluid, "e300FilePath": str(source)}
                    for alias, source in bindings.items()
                }
        elif refs:
            raise ValueError("Provide explicit bindings for named E300 fluids")
        return model
    if bindings:
        raise ValueError("Unused bindings on compact feed")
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


def deck_text(data):
    text = data.decode("ascii")
    if (
        not text.strip()
        or "\x00" in text
        or re.search(r"\bINCLUDE\b", text, re.IGNORECASE)
    ):
        raise ValueError("Supply a nonempty standalone ASCII E300 deck without INCLUDE")
    return text


def common_basis(text):
    """Permit only ZI to differ. Never remap pseudo-components by name."""
    normalized = text.replace("\r\n", "\n")
    counts = re.findall(r"(?m)^[ \t]*NCOMPS[ \t]*\n\s*(\d+)\s*/", normalized)
    sections = list(re.finditer(r"(?m)^[ \t]*ZI[ \t]*\n([^/]*)/", normalized))
    if len(counts) != 1 or len(sections) != 1:
        raise ValueError("Named fluids require one NCOMPS and a plain ZI block")
    section = sections[0]
    tokens = section[1].split()
    if any(
        not re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", token
        )
        for token in tokens
    ):
        raise ValueError("Use explicit decimal mole fractions in ZI")
    values = [float(x) for x in tokens]
    if (
        len(values) != int(counts[0])
        or not all(math.isfinite(v) and 0 <= v <= 1 for v in values)
        or abs(math.fsum(values) - 1) > 1e-8
    ):
        raise ValueError("ZI must give one mole fraction per component summing to one")
    return normalized[: section.start(1)], normalized[section.end(1) :]


def pack(case, data, bindings=None):
    bindings = bindings or {}
    definition(case, "fluid.e300", bindings)
    text = deck_text(data)
    record = {
        "format": "neqsim.e300-case/1",
        "release": RELEASE,
        "case": case,
        "sha256": hashlib.sha256(data).hexdigest(),
        "e300": text,
    }

    if bindings:
        basis = common_basis(text)
        record["format"] = "neqsim.e300-case/2"
        record["fluids"] = {}
        for alias, raw in bindings.items():
            other = deck_text(raw)
            if common_basis(other) != basis:
                raise ValueError(
                    f"Fluid {alias} differs outside ZI. Use a common E300 characterization"
                )
            record["fluids"][alias] = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "e300": other,
            }
    return record


def verified_assets(record):
    if (
        not isinstance(record, dict)
        or not isinstance(record.get("e300"), str)
        or not record["e300"]
    ):
        raise ValueError("Missing embedded E300 text")
    data = record["e300"].encode("ascii")
    entries = record.get("fluids", {})
    if not isinstance(entries, dict) or any(
        not isinstance(v, dict) or not isinstance(v.get("e300"), str)
        for v in entries.values()
    ):
        raise ValueError("Invalid named E300 asset")
    bindings = {k: v["e300"].encode("ascii") for k, v in entries.items()}
    if pack(record.get("case"), data, bindings) != record:
        raise ValueError("Check case format, plugin release, fields and E300 checksum")
    return data, bindings


def embedded_definition(case, data, bindings=None):
    """Compile verified E300 bytes into the core inline process contract."""
    bindings = bindings or {}
    placeholders = {alias: alias for alias in bindings}
    model = definition(case, "embedded.e300", placeholders)

    def embed(fluid, raw):
        text = deck_text(raw)
        if text.encode("utf-8") != raw:
            raise ValueError("Inline E300 text must round-trip as UTF-8")
        fluid.pop("e300FilePath")
        fluid["e300"] = {
            "text": text,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    embed(model["fluid"], data)
    for alias, raw in bindings.items():
        embed(model["fluids"][alias], raw)
    return model


def replay(record, call, inline=False):
    data, bindings = verified_assets(record)
    if inline:
        return call(
            "runProcess",
            {"processJson": embedded_definition(record["case"], data, bindings)},
        )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp).resolve() / "fluid.e300"
        path.write_bytes(data)
        paths = {}
        for i, (alias, raw) in enumerate(bindings.items()):
            paths[alias] = path.with_name(f"fluid-{i}.e300")
            paths[alias].write_bytes(raw)
        return call(
            "runProcess", {"processJson": definition(record["case"], path, paths)}
        )


def export_spec(spec, kind):
    """Export editable conditions and equipment without the reservoir data."""
    if kind == "json":
        return json.dumps(spec, indent=2).encode() + b"\n"
    root = ET.Element("simulation", {k: v for k, v in spec.items() if k != "process"})
    for item in spec.get("process", []):
        ET.SubElement(
            root,
            item["type"],
            {
                k: ",".join(v) if k == "inlets" else str(v)
                for k, v in item.items()
                if k != "type"
            },
        )
    ET.indent(root)
    encoded = ET.tostring(root, encoding="utf-8") + b"\n"
    refs = {
        u["fluidRef"]: u["fluidRef"] for u in spec.get("process", []) if "fluidRef" in u
    }
    if definition(parse(encoded), "deck", refs) != definition(spec, "deck", refs):
        raise ValueError("XML cannot preserve this case")
    return encoded


def native_spec(model, default_name, named):
    """Translate the canonical runProcess E300 subset without opening model paths."""
    if set(model) - {"fluid", "fluids", "process"}:
        raise ValueError(
            "Unsupported native fields: "
            + str(sorted(set(model) - {"fluid", "fluids", "process"}))
        )
    if not isinstance(model.get("process"), list) or not model["process"]:
        raise ValueError("Native process must be a nonempty array")
    fluids = model.get("fluids", {})
    if not isinstance(fluids, dict) or set(fluids) != set(named):
        raise ValueError("Native fluids must match the explicit --bind aliases")

    def number(value, field):
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or abs(value) > sys.float_info.max
            or not math.isfinite(value)
        ):
            raise ValueError(f"{field} requires a finite JSON number")
        return value

    def conditions(fluid, filename, label):
        fields = {"temperature", "pressure", "e300FilePath"}
        if not isinstance(fluid, dict) or set(fluid) != fields:
            raise ValueError(
                f"{label} requires only temperature (K), pressure (bara) and e300FilePath"
            )
        if (
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", filename)
            or fluid["e300FilePath"] != filename
        ):
            raise ValueError(
                f"{label}.e300FilePath must match the explicitly supplied deck basename"
            )
        return {
            "temperature": f"{number(fluid['temperature'], label + '.temperature')} K",
            "pressure": f"{number(fluid['pressure'], label + '.pressure')} bara",
        }

    spec = conditions(model.get("fluid"), default_name, "fluid")
    for alias, filename in named.items():
        validate_alias(alias)
        conditions(fluids[alias], filename, f"fluids.{alias}")
        if any(
            fluids[alias][k] != model["fluid"][k] for k in ("temperature", "pressure")
        ):
            raise ValueError(f"fluids.{alias} conditions differ from the feed defaults")
    if (
        len({name.casefold() for name in (default_name, *named.values())})
        != len(named) + 1
    ):
        raise ValueError("Use a distinct deck basename per native binding")

    units = model["process"]
    if units != [{"type": "Stream", "name": "feed"}]:
        spec["process"] = []
        for index, unit in enumerate(units):
            label = f"process[{index}]"
            if not isinstance(unit, dict) or set(unit) - {
                "type",
                "name",
                "inlet",
                "inlets",
                "fluidRef",
                "properties",
            }:
                raise ValueError(f"{label} has unsupported native fields")
            item = dict(unit)
            props = item.pop("properties", {})
            if not isinstance(props, dict) or ("properties" in unit and not props):
                raise ValueError(f"{label}.properties must be a nonempty object")
            if "outTemperature" in props and "outletTemperature" in props:
                raise ValueError(
                    f"{label}.properties supplies both outTemperature and outletTemperature"
                )
            for key, value in props.items():
                field = f"{label}.properties.{key}"
                if key == "isentropicEfficiency":
                    item[key] = number(value, field)
                elif key in (
                    "flowRate",
                    "pressure",
                    "temperature",
                    "outletPressure",
                    "outTemperature",
                    "outletTemperature",
                ):
                    if (
                        not isinstance(value, list)
                        or len(value) != 2
                        or not isinstance(value[1], str)
                    ):
                        raise ValueError(f"{field} requires [number, unit]")
                    target = (
                        "outTemperature"
                        if key in ("outTemperature", "outletTemperature")
                        else key
                    )
                    item[target] = f"{number(value[0], field)} {value[1]}"
                else:
                    raise ValueError(f"Unsupported {field}")
            spec["process"].append(item)
    # Exact reconstruction catches properties that the compact representation
    # cannot express. Do not permit normalization to hide a model change.
    normalized = json.loads(json.dumps(model))
    for unit in normalized["process"]:
        props = unit.get("properties", {})
        if "outletTemperature" in props:
            props["outTemperature"] = props.pop("outletTemperature")
    if definition(spec, default_name, named) != normalized:
        raise ValueError(
            "Native definition cannot round-trip exactly. Use canonical K, bara and kg/hr properties"
        )
    return spec


def unpack(record, target):
    """Create a new, self-contained native working directory for a trusted case."""
    data, bindings = verified_assets(record)
    default = "default.e300"
    named = {alias: f"fluid-{alias}.e300" for alias in bindings}
    model = definition(record["case"], default, named)
    native_spec(model, default, named)
    encoded = json.dumps(model, indent=2, allow_nan=False).encode() + b"\n"
    target.mkdir(mode=0o700)
    created = []
    try:
        # Publish process.json last so consumers never see an incomplete deck set.
        for name, raw in [
            (default, data),
            *((named[k], v) for k, v in bindings.items()),
            ("process.json", encoded),
        ]:
            if len(raw) > LIMIT:
                raise ValueError("Native output exceeds 2 MiB")
            path = target / name
            with path.open("xb") as stream:
                created.append(path)
                stream.write(raw)
    except (OSError, ValueError):
        for path in created:
            path.unlink(missing_ok=True)
        target.rmdir()
        raise


def write_new(path, encoded):
    if len(encoded) > LIMIT:
        raise ValueError("Output exceeds 2 MiB")
    with path.open("xb") as stream:
        stream.write(encoded)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    save = commands.add_parser("save")
    save.add_argument("spec", type=Path)
    save.add_argument("fluid", type=Path)
    save.add_argument("output", type=Path)
    save.add_argument("--bind", action="append", default=[], metavar="ALIAS=DECK")
    run = commands.add_parser("run")
    run.add_argument("project", type=Path)
    run.add_argument(
        "--inline-e300",
        action="store_true",
        help="send verified deck text and checksum without a temporary host path",
    )
    export = commands.add_parser("export", help="write just the editable specification")
    export.add_argument("project", type=Path)
    export.add_argument("output", type=Path)
    export.add_argument("--format", choices=("json", "xml"), default="json")
    revise = commands.add_parser("revise", help="reuse the verified deck in a new case")
    revise.add_argument("project", type=Path)
    revise.add_argument("spec", type=Path)
    revise.add_argument("output", type=Path)
    native = commands.add_parser(
        "unpack", help="write process.json and private E300 decks to a new directory"
    )
    native.add_argument("project", type=Path)
    native.add_argument("directory", type=Path)
    args = cli.parse_args()
    if args.action != "save":
        record = load_record(read(args.project).decode("utf-8"))
    if args.action == "unpack":
        unpack(record, args.directory)
        return 0
    if args.action == "export":
        verified_assets(record)
        write_new(args.output, export_spec(record["case"], args.format))
        return 0
    if args.action in ("save", "revise"):
        if args.action == "save":
            data, bindings = read(args.fluid), {}
            size = len(data)
            filenames = {}
            for pair in args.bind:
                alias, _, source = pair.partition("=")
                validate_alias(alias)
                if not source or alias in bindings:
                    raise ValueError(
                        "Use a unique --bind alias=deck for each named fluid"
                    )
                filenames[alias] = Path(source).name
                bindings[alias] = read(Path(source))
                size += len(bindings[alias])
                if size > LIMIT:
                    raise ValueError("E300 assets exceed 2 MiB")
        else:
            data, bindings = verified_assets(record)
        spec = parse(read(args.spec))
        if isinstance(spec, dict) and "fluid" in spec:
            if args.action == "save":
                spec = native_spec(spec, args.fluid.name, filenames)
            else:
                spec = native_spec(
                    spec, "default.e300", {k: f"fluid-{k}.e300" for k in bindings}
                )
        saved = pack(spec, data, bindings)
        write_new(args.output, json.dumps(saved, indent=2).encode() + b"\n")
        return 0

    from mcp_stdio import call, engineering_failed

    response = replay(record, call, inline=args.inline_e300)
    print(json.dumps(response))
    return int(engineering_failed(response))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, ET.ParseError, RuntimeError) as exc:
        sys.exit(str(exc))

