"""Browse, flash, check, add and share NeqSim fluids from a fluid library.

A fluid is either an Eclipse E300 deck (a characterized reservoir fluid) or a NeqSim `fluid` block with
defined components (a gas or liquid), kept as a plain file with a small `.meta.json` next to it. This
mirrors the process library (`scripts/library.py`) and uses the same layers.

    python scripts/fluid_library.py                       # list every fluid
    python scripts/fluid_library.py list --kind reservoir --type gas-condensate --water with
    python scripts/fluid_library.py show NAME             # description, composition, model results
    python scripts/fluid_library.py flash NAME --temperature 80:C --pressure 50:bara
    python scripts/fluid_library.py process-block NAME    # the `fluid` block (or E300 steps) for a process
    python scripts/fluid_library.py add my_fluid.e300     # store your own, private by default
    python scripts/fluid_library.py share MY_NAME         # prepare a pull request
    python scripts/fluid_library.py check [--run]         # offline checks, `--run` also flashes through NeqSim
    python scripts/fluid_library.py index                 # stamp file hashes and rebuild the index

Layers, searched in this order: user (private, outside git), community, core. The user layer is
`$NEQSIM_FLUID_LIBRARY_USER` or `~/.neqsim-fluid-library`.

Engineering stays in NeqSim. Flashes run through the NeqSim MCP tools (`runFlash` for fluids with defined
components, `runProcess` through `e300_case.py` for E300 decks). This script only finds, checks and stores
files. The shipped fluids are SYNTHETIC: invented compositions, not measured fluids.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _runtime_release import RELEASE

SKILL = Path(__file__).resolve().parents[1]
LIB = SKILL / "library" / "fluids"
LAYERS = ("user", "community", "core")
KINDS = ("reservoir", "gas", "liquid")
REQUIRED = ("title", "description", "kind", "status", "tags", "classification", "format", "file",
            "eos", "source", "validated")
STATUSES = ("synthetic", "tested", "measured", "user")


def user_root():
    return Path(os.environ.get("NEQSIM_FLUID_LIBRARY_USER") or Path.home() / ".neqsim-fluid-library")


def layer_root(layer):
    return user_root() if layer == "user" else LIB / layer


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def meta_files(root):
    if not root.is_dir():
        return []
    found = sorted(root.glob("*.meta.json"))
    for sub in sorted(p for p in root.iterdir() if p.is_dir()):  # community/<author>/
        found += sorted(sub.glob("*.meta.json"))
    return found


def discover(layers=LAYERS):
    """name -> dict(layer, dir, meta); a higher layer hides a lower one of the same name."""
    found = {}
    for layer in reversed(layers):
        for meta_path in meta_files(layer_root(layer)):
            name = meta_path.name[: -len(".meta.json")]
            found[name] = {"name": name, "layer": layer, "dir": meta_path.parent, "meta": read_json(meta_path),
                           "meta_path": meta_path}
    return found


def find(name):
    entries = discover()
    if name not in entries:
        raise SystemExit(f"No fluid named {name!r}. Run `fluid_library.py list`.")
    return entries[name]


def data_file(entry):
    return entry["dir"] / entry["meta"]["file"]


def composition(meta):
    """Component -> mole fraction (0..1), from either metadata form."""
    if "compositionMolFraction" in meta:
        return dict(meta["compositionMolFraction"])
    return {k: v / 100.0 for k, v in meta.get("compositionMolPct", {}).items()}


def has_water(meta):
    return any(k.lower() == "water" for k in composition(meta))


def table(rows, header):
    rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(header)]
    line = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths)).rstrip()  # noqa: E731
    return "\n".join([line(header), line(["-" * w for w in widths])] + [line(r) for r in rows])


def deck_header(path):
    """(number of components, component names, EOS, reservoir T in C) from an E300 deck."""
    lines = [ln.strip() for ln in Path(path).read_text(encoding="ascii", errors="replace").splitlines()]

    def block(keyword):
        i = lines.index(keyword)
        out = []
        for ln in lines[i + 1:]:
            if ln.startswith("--"):
                continue
            out.append(ln)
            if ln.endswith("/"):
                break
        return out

    ncomps = int(block("NCOMPS")[0].rstrip("/ ").split()[0])
    names = [ln for ln in block("CNAMES") if ln != "/"]
    eos = block("EOS")[0].rstrip("/ ").strip()
    rtemp = float(block("RTEMP")[0].rstrip("/ ").split()[0])
    return ncomps, names, eos, rtemp


# ---- commands that need no NeqSim -------------------------------------------------------------

def cmd_list(args):
    rows = []
    for name, e in sorted(discover().items()):
        m = e["meta"]
        if args.kind and m["kind"] != args.kind:
            continue
        if args.type and m.get("reservoirType") != args.type:
            continue
        if args.water == "with" and not has_water(m):
            continue
        if args.water == "without" and has_water(m):
            continue
        text = " ".join([name, m["title"], m["description"], " ".join(m["tags"])]).lower()
        if args.search and args.search.lower() not in text:
            continue
        rows.append([name, e["layer"], m["kind"], m["status"], m["eos"], "yes" if has_water(m) else "no",
                     m["title"]])
    print(table(rows, ["Name", "Layer", "Kind", "Status", "EoS", "Water", "Title"]))
    print(f"\n{len(rows)} fluids. `fluid_library.py show NAME` for details; `flash NAME` to flash one.")


def cmd_show(args):
    e = find(args.name)
    m, path = e["meta"], data_file(e)
    print(f"{args.name}   [{e['layer']}, {m['kind']}, {m['status']}]")
    print(f"  {m['title']}\n  {m['description']}")
    print(f"  EoS {m['eos']}; format {m['format']}; file {path}")
    comp = composition(m)
    print("\nComposition (mole fraction):")
    print(table([[k, f"{v:.6g}"] for k, v in comp.items()], ["Component", "z"]))
    if m["format"] == "lab-json":
        print("\nNot characterized yet. Route the study first and read the PVT workflows:\n"
              f"  python scripts/route.py \"characterize {args.name} to PVT data\"\n"
              "The MCP characterizeFluid tool needs a bubble point and fails for gases and condensates;\n"
              "use the local route in references/lab-to-e300.md for those (NeqSim 3.32.0).")
    if "characterization" in m and "tbpModel" in m["characterization"]:
        ch = m["characterization"]
        print(f"\nCharacterization: {ch['tbpModel']}; {ch['lumping']}; {ch['tuning']}")
        print(f"  C6 cut {ch['c6Cut']['gMol']} g/mol, {ch['c6Cut']['densityGcm3']} g/cm3 ({ch['c6Cut']['basis']})")
        p = ch["plusFraction"]
        print(f"  C7+ {p['molPct']} mol%, {p['gMol']} g/mol, {p['densityGcm3']} g/cm3 ({p['basis']})")
        print(f"  Reservoir temperature {m['reservoirTemperature_C']} C; {m['numberOfComponents']} components in the deck")
    if m.get("computed"):
        print("\nModel results (NeqSim, for this composition):")
        print(json.dumps(m["computed"], indent=2))
        print(f"  {m.get('computedBasis', '')}")
    v = m["validated"]
    print(f"\nChecked with NeqSim {v['neqsim']} on {v['date']}. {v['notes']}")
    print(f"Classification: {m['classification']}. Source: {m['source']}")


def cmd_process_block(args):
    e = find(args.name)
    m, path = e["meta"], data_file(e)
    if m["format"] == "fluid-json":
        print(json.dumps({"fluid": read_json(path)}, indent=2))
        print("\n# Put this `fluid` block at the top of a NeqSim process definition (see scripts/library.py).",
              file=sys.stderr)
    elif m["format"] == "lab-json":
        print(f"{args.name} is an uncharacterized lab input: {path}\n"
              "Characterize it with the MCP tool characterizeFluid (reportJson = the `reportJson` object) or the\n"
              "local route in references/lab-to-e300.md, then use the E300 deck.")
    else:
        print(f"Reservoir fluid {args.name} is an E300 deck: {path}\n"
              "Use it in a process through the E300 route (references/e300-cases.md):\n"
              f"  python scripts/e300_case.py save case.json {path} saved.case.json\n"
              "  python scripts/e300_case.py run saved.case.json")


def check_offline():
    problems = []
    entries = discover()
    for name, e in sorted(entries.items()):
        m, path = e["meta"], e["dir"] / e["meta"].get("file", "")
        for key in REQUIRED:
            if key not in m:
                problems.append(f"{name}: metadata lacks {key!r}")
        if m.get("kind") not in KINDS:
            problems.append(f"{name}: kind {m.get('kind')!r} is not one of {KINDS}")
        if m.get("status") not in STATUSES:
            problems.append(f"{name}: status {m.get('status')!r} is not one of {STATUSES}")
        if not path.is_file():
            problems.append(f"{name}: file {m.get('file')!r} is missing")
            continue
        if e["layer"] != "user" and m.get("sha256") != sha(path):
            problems.append(f"{name}: file changed since `index` stamped it (run `fluid_library.py index`)")
        comp = composition(m)
        total = sum(comp.values())
        if abs(total - 1.0) > 1e-6:
            problems.append(f"{name}: mole fractions sum to {total:.8f}, not 1")
        if m.get("format") == "e300":
            try:
                ncomps, names, eos, rtemp = deck_header(path)
            except (ValueError, IndexError) as error:
                problems.append(f"{name}: cannot read the E300 header ({error})")
                continue
            if ncomps != len(names):
                problems.append(f"{name}: NCOMPS {ncomps} but {len(names)} component names")
            if ncomps != m.get("numberOfComponents"):
                problems.append(f"{name}: metadata says {m.get('numberOfComponents')} components, deck {ncomps}")
            if eos != m["eos"]:
                problems.append(f"{name}: metadata EoS {m['eos']}, deck {eos}")
            if m.get("reservoirTemperature_C") is not None and abs(rtemp - m["reservoirTemperature_C"]) > 1e-6:
                problems.append(f"{name}: metadata reservoir T {m['reservoirTemperature_C']}, deck {rtemp}")
        elif m.get("format") == "lab-json":
            rep = read_json(path)["reportJson"]
            lab_total = sum(rep["componentsMolPct"].values()) + sum(t["molPct"] for t in rep["tbp"]) + rep["plus"]["molPct"]
            if abs(lab_total - 100.0) > 1e-3:
                problems.append(f"{name}: lab input sums to {lab_total:.4f} mol%, not 100")
        elif m.get("format") == "fluid-json":
            block = read_json(path)
            if block.get("components") != m.get("compositionMolFraction"):
                problems.append(f"{name}: metadata composition differs from the fluid file")
        if m.get("classification") not in ("public", "confidential"):
            problems.append(f"{name}: classification must be public or confidential")
        if e["layer"] in ("core", "community") and m.get("classification") != "public":
            problems.append(f"{name}: a shipped fluid must be public")
    index_path = LIB / "index.json"
    shipped = {n: e for n, e in entries.items() if e["layer"] != "user"}
    if not index_path.is_file():
        problems.append("index.json is missing (run `fluid_library.py index`)")
    elif read_json(index_path) != build_index(shipped):
        problems.append("index.json is out of date (run `fluid_library.py index`)")
    return problems, len(entries)


# ---- commands that run NeqSim ---------------------------------------------------------------------

def quantity(text, units):
    value, _, unit = text.partition(":")
    unit = unit or units[0]
    if unit not in units:
        raise SystemExit(f"Unit {unit!r} is not one of {units}")
    return float(value), unit


def run_flash(cases):
    done = subprocess.run([sys.executable, str(SKILL / "scripts/mcp_stdio.py"), "--batch", "runFlash"],
                          input=json.dumps(cases), capture_output=True, text=True, cwd=SKILL)
    replies = []
    for line in done.stdout.splitlines():
        if line.strip().startswith("{"):
            replies.append(json.loads(json.loads(line)["content"][0]["text"]))
    if len(replies) != len(cases):
        raise SystemExit("runFlash gave no usable reply. Run `python scripts/mcp_stdio.py --doctor`.\n"
                         + done.stderr[-600:])
    return replies


def run_e300(deck, temperature_c, pressure_bara):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_json(tmp / "case.json", {"temperature": f"{temperature_c} C", "pressure": f"{pressure_bara} bara"})
        script = str(SKILL / "scripts/e300_case.py")
        saved = subprocess.run([sys.executable, script, "save", str(tmp / "case.json"), str(deck),
                                str(tmp / "saved.case.json")], capture_output=True, text=True, cwd=SKILL)
        if saved.returncode:
            raise SystemExit("e300_case save failed:\n" + (saved.stderr or saved.stdout)[-800:])
        ran = subprocess.run([sys.executable, script, "run", str(tmp / "saved.case.json")],
                             capture_output=True, text=True, cwd=SKILL)
    for line in ran.stdout.splitlines():
        if line.strip().startswith("{"):
            return json.loads(json.loads(line)["content"][0]["text"])
    raise SystemExit("e300_case run gave no usable reply:\n" + (ran.stderr or ran.stdout)[-800:])


def phases_of(reply):
    """Phase name -> (density kg/m3, molar mass g/mol) from a runProcess feed report."""
    out = {}
    for phase, props in reply.get("report", {}).get("feed", {}).get("properties", {}).items():
        if phase == "overall":
            continue
        try:
            out[phase] = (float(props["density"]["value"]), float(props["molar mass"]["value"]) * 1000.0)
        except KeyError:
            continue
    return out


def cmd_flash(args):
    e = find(args.name)
    m, path = e["meta"], data_file(e)
    temperature, tunit = quantity(args.temperature, ("C", "K", "F"))
    pressure, punit = quantity(args.pressure, ("bara", "barg", "Pa", "kPa", "MPa", "psi", "atm"))
    if m["format"] == "lab-json":
        raise SystemExit("This is an uncharacterized lab input; characterize it first (`process-block NAME`). "
                         "Flash the characterized E300 sibling instead.")
    if m["format"] == "fluid-json":
        reply = run_flash([{"components": composition(m), "temperature": temperature, "temperatureUnit": tunit,
                            "pressure": pressure, "pressureUnit": punit, "eos": m["eos"], "flashType": "TP"}])[0]
        gate = reply.get("qualityGate", {})
        print(f"{args.name}: {m['eos']} TP flash at {temperature:g} {tunit}, {pressure:g} {punit}")
        print(f"  status {reply.get('status')}, quality gate {gate.get('verdict')}")
        flash = reply.get("data", {}).get("flash", {})
        print(f"  phases: {', '.join(flash.get('phases', []))}")
        for phase, props in reply.get("data", {}).get("fluid", {}).get("properties", {}).items():
            if isinstance(props, dict) and "density" in props and "molar mass" in props:
                print(f"  {phase}: density {float(props['density']['value']):.2f} kg/m3, "
                      f"molar mass {float(props['molar mass']['value']) * 1000:.2f} g/mol")
        print("  No mixing rule was supplied to runFlash. The tool default was used.")
        return
    if (tunit, punit) != ("C", "bara"):
        raise SystemExit("For an E300 fluid give the temperature in C and the pressure in bara.")
    reply = run_e300(path, temperature, pressure)
    gate = reply.get("qualityGate", {})
    print(f"{args.name}: E300 feed flash at {temperature:g} C, {pressure:g} bara")
    print(f"  status {reply.get('status')}, quality gate {gate.get('verdict')}")
    for phase, (rho, mw) in phases_of(reply).items():
        print(f"  {phase}: density {rho:.2f} kg/m3, molar mass {mw:.2f} g/mol")
    if reply.get("warnings"):
        print("  warnings:", reply["warnings"])


def close(a, b, rel=2e-3, absolute=1e-3):
    return abs(a - b) <= max(absolute, rel * abs(b))


def check_run():
    """Flash every shipped fluid through NeqSim and compare with its stored model results."""
    problems = []
    entries = {n: e for n, e in discover().items() if e["layer"] != "user"}
    defined = [(n, e) for n, e in sorted(entries.items()) if e["meta"]["format"] == "fluid-json"]
    cases, plan = [], []
    for name, e in defined:
        m = e["meta"]
        ref = m["computed"]["referenceFlash"]
        cases.append({"components": composition(m), "temperature": ref["temperature_C"], "temperatureUnit": "C",
                      "pressure": ref["pressure_bara"], "pressureUnit": "bara", "eos": m["eos"], "flashType": "TP"})
        plan.append((name, "TP", ref))
        sat = m["computed"].get("saturation")
        if sat:
            if sat["flashType"] == "dewPointT":
                cases.append({**cases[-1], "flashType": "dewPointT"})
            else:
                cases.append({**cases[-1], "flashType": "bubblePointP", "temperature": sat["temperature_C"]})
            plan.append((name, sat["flashType"], sat))
    for (name, kind, stored), reply in zip(plan, run_flash(cases) if cases else []):
        gate = reply.get("qualityGate", {}).get("verdict")
        if reply.get("status") != "success" or gate != "passed":
            problems.append(f"{name}: {kind} flash failed ({reply.get('message') or gate})")
            continue
        fluid, flash = reply["data"]["fluid"], reply["data"]["flash"]
        if kind == "TP":
            if flash["phases"] != stored["phases"]:
                problems.append(f"{name}: phases {flash['phases']} differ from stored {stored['phases']}")
            overall = fluid["properties"].get("overall", {})
            density = float(overall["density"]["value"]) if "density" in overall else fluid.get("density_kgm3")
            if density is None or not close(density, stored["density_kgm3"]):
                problems.append(f"{name}: density {density} differs from stored {stored['density_kgm3']}")
        elif kind == "bubblePointP":
            got = float(fluid["conditions"]["overall"]["pressure"]["value"])
            if not close(got, stored["pressure_bara"]):
                problems.append(f"{name}: bubble point {got:.3f} bara differs from stored {stored['pressure_bara']}")
        else:
            got = float(fluid["conditions"]["temperature_K"]) - 273.15
            if not close(got, stored["temperature_C"], absolute=0.05):
                problems.append(f"{name}: dew point {got:.2f} C differs from stored {stored['temperature_C']}")
    for name, e in sorted(entries.items()):
        m = e["meta"]
        if m["format"] == "lab-json" and m["reservoirType"] in ("oil", "heavy-oil") and not has_water(m):
            done = subprocess.run([sys.executable, str(SKILL / "scripts/mcp_stdio.py"), "--call", "characterizeFluid",
                                   "--input", str(data_file(e))], capture_output=True, text=True, cwd=SKILL)
            line = next((ln for ln in done.stdout.splitlines() if ln.startswith("{")), "{}")
            reply = json.loads(json.loads(line)["content"][0]["text"]) if line != "{}" else {}
            pb = reply.get("before", {}).get("pbBara")
            twin = discover().get(name.replace("-uncharacterized", ""))
            ref = twin["meta"]["computed"].get("saturationPressureAtReservoirT_bara") if twin else None
            if pb is None or ref is None or not close(pb, ref, rel=2e-3):
                problems.append(f"{name}: characterizeFluid bubble point {pb} vs characterized deck {ref}")
            continue
        if m["format"] != "e300":
            continue
        reply = run_e300(data_file(e), m["reservoirTemperature_C"], 200.0)
        gate = reply.get("qualityGate", {}).get("verdict")
        if reply.get("status") != "success" or gate != "passed":
            problems.append(f"{name}: E300 feed flash failed ({reply.get('message') or gate})")
    return problems, len(entries)


def cmd_check(args):
    problems, count = check_offline()
    print(f"Offline checks on {count} fluids: " + ("all pass" if not problems else f"{len(problems)} problem(s)"))
    if args.run and not problems:
        run_problems, shipped = check_run()
        problems += run_problems
        print(f"NeqSim {RELEASE} flash of {shipped} shipped fluids: "
              + ("all pass" if not run_problems else f"{len(run_problems)} problem(s)"))
    for p in problems:
        print("  -", p)
    if problems:
        raise SystemExit(1)


# ---- index, add, share ------------------------------------------------------------------------------

def build_index(shipped):
    cases = []
    for name, e in sorted(shipped.items()):
        m = e["meta"]
        cases.append({"name": name, "layer": e["layer"], "kind": m["kind"], "status": m["status"],
                      "title": m["title"], "description": m["description"], "tags": m["tags"],
                      "eos": m["eos"], "format": m["format"], "water": has_water(m),
                      "file": str((e["dir"] / m["file"]).relative_to(LIB)).replace("\\", "/"),
                      "sha256": m.get("sha256")})
    return {"release": RELEASE, "fluids": cases}


def cmd_index(_args):
    shipped = {n: e for n, e in discover().items() if e["layer"] != "user"}
    for e in shipped.values():
        e["meta"]["sha256"] = sha(data_file(e))
        write_json(e["meta_path"], e["meta"])
    index = build_index(shipped)
    write_json(LIB / "index.json", index)
    rows = [f"| `{c['name']}` | {c['kind']} | {c['eos']} | {'yes' if c['water'] else 'no'} | {c['title']} |"
            for c in index["fluids"]]
    (LIB / "INDEX.md").write_text(
        "# Fluid library index\n\nMade by `python scripts/fluid_library.py index`. Every shipped fluid is "
        "synthetic: an invented composition, not a measured fluid.\n\n"
        "| Fluid | Kind | EoS | Water | Title |\n| --- | --- | --- | --- | --- |\n" + "\n".join(rows) + "\n",
        encoding="utf-8")
    print(f"Indexed {len(index['fluids'])} fluids: index.json and INDEX.md written.")


def valid_name(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,62}", name):
        raise SystemExit("Use lower-case letters, digits and hyphens for the name, for example my-gas-condensate.")


def cmd_add(args):
    src = Path(args.file)
    if not src.is_file():
        raise SystemExit(f"No such file: {src}")
    name = args.name or re.sub(r"[^a-z0-9]+", "-", src.stem.lower()).strip("-")
    valid_name(name)
    if name in discover(("user",)) and not args.force:
        raise SystemExit(f"{name} is already in your private layer. Use --force to replace it.")
    root = user_root()
    root.mkdir(parents=True, exist_ok=True)
    meta = {"title": args.title or name, "description": args.description or "Added by the user.",
            "status": "user", "tags": [t for t in (args.tags or "").split(",") if t] + ["user"],
            "classification": args.classification, "source": args.source or "user",
            "validated": {"neqsim": RELEASE, "date": datetime.date.today().isoformat(),
                          "notes": "Stored by `add`; not flashed. Run `fluid_library.py flash NAME`."}}
    if src.suffix.lower() == ".e300":
        target = root / f"{name}.e300"
        shutil.copyfile(src, target)
        try:
            ncomps, names, eos, rtemp = deck_header(target)
        except (ValueError, IndexError) as error:
            target.unlink()
            raise SystemExit(f"Not a readable E300 deck: {error}")
        meta.update(kind="reservoir", format="e300", file=target.name, eos=eos, reservoirTemperature_C=rtemp,
                    numberOfComponents=ncomps, tags=meta["tags"] + ["reservoir", "E300"])
        meta["componentNames"] = names
    else:
        raw = read_json(src)
        block = raw.get("fluid", raw)
        comps = block.get("components")
        if not isinstance(comps, dict) or abs(sum(comps.values()) - 1.0) > 1e-6:
            raise SystemExit("A fluid file needs `components` (mole fractions that sum to 1). "
                             "Give mole fractions, not percentages.")
        target = root / f"{name}.fluid.json"
        write_json(target, {k: block[k] for k in ("model", "mixingRule", "temperature", "pressure", "components")
                            if k in block})
        meta.update(kind=args.kind or "gas", format="fluid-json", file=target.name, eos=block.get("model", "SRK"),
                    mixingRule=block.get("mixingRule"), compositionMolFraction=comps,
                    tags=meta["tags"] + ["defined components"])
    write_json(root / f"{name}.meta.json", meta)
    print(f"Stored {name} in {root} ({meta['classification']}).")
    if meta["classification"] == "confidential":
        print("It is confidential: a fluid composition can identify a real field. Keep this folder in "
              "approved storage. Use --classification public only for fluids that may be public.")


def cmd_share(args):
    entries = discover(("user",))
    if args.name not in entries:
        raise SystemExit(f"{args.name} is not in your private layer.")
    e = entries[args.name]
    if e["meta"]["classification"] != "public":
        raise SystemExit(f"{args.name} is confidential and cannot be shared. Re-add it with "
                         "--classification public only if the fluid and data may be public.")
    author = re.sub(r"[^a-z0-9]+", "-", (args.author or os.environ.get("USER") or "me").lower()).strip("-")
    target = LIB / "community" / author
    target.mkdir(parents=True, exist_ok=True)
    meta = dict(e["meta"], status="synthetic" if args.synthetic else "user")
    shutil.copyfile(data_file(e), target / meta["file"])
    write_json(target / f"{args.name}.meta.json", meta)
    print(f"Copied {args.name} to {target}.\nNext: python scripts/fluid_library.py index && "
          "python scripts/fluid_library.py check, then commit on a branch, push to your fork and open a pull request.")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = cli.add_subparsers(dest="command")
    ls = commands.add_parser("list")
    ls.add_argument("--kind", choices=KINDS)
    ls.add_argument("--water", choices=("with", "without"))
    ls.add_argument("--type", choices=("gas", "gas-condensate", "oil", "heavy-oil"), help="reservoir fluid type")
    ls.add_argument("--search")
    for name in ("show", "process-block"):
        commands.add_parser(name).add_argument("name")
    fl = commands.add_parser("flash")
    fl.add_argument("name")
    fl.add_argument("--temperature", required=True, help="value:unit, for example 80:C")
    fl.add_argument("--pressure", required=True, help="value:unit, for example 50:bara")
    ck = commands.add_parser("check")
    ck.add_argument("--run", action="store_true", help="also flash every shipped fluid through NeqSim")
    commands.add_parser("index")
    ad = commands.add_parser("add")
    ad.add_argument("file")
    ad.add_argument("--name")
    ad.add_argument("--title")
    ad.add_argument("--description")
    ad.add_argument("--tags")
    ad.add_argument("--kind", choices=("gas", "liquid"))
    ad.add_argument("--source")
    ad.add_argument("--classification", choices=("public", "confidential"), default="confidential")
    ad.add_argument("--force", action="store_true")
    sh = commands.add_parser("share")
    sh.add_argument("name")
    sh.add_argument("--author")
    sh.add_argument("--synthetic", action="store_true", help="mark the shared fluid as invented")
    args = cli.parse_args(argv)
    handlers = {None: lambda a: cmd_list(argparse.Namespace(kind=None, water=None, search=None, type=None)),
                "list": cmd_list, "show": cmd_show, "process-block": cmd_process_block, "flash": cmd_flash,
                "check": cmd_check, "index": cmd_index, "add": cmd_add, "share": cmd_share}
    handlers[args.command](args)


if __name__ == "__main__":
    main()
