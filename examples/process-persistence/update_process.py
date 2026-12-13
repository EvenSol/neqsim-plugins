"""Change a saved process model, re-solve it and write the report; or sweep one input.

  update  BASE OUTDIR [--set "LP valve.outlet_pressure_bara=5" ...] [--patch patch.json]
                      [--prev REPORT_DIR_OR_JSON] [--note TEXT] [--source TEXT]
  sweep   BASE OUTDIR --vary "LP valve.outlet_pressure_bara=3,5,8,10,15"

BASE is a case.json, a report.json, or a folder written by this tool (it holds case.json).
Using an earlier report.json or folder as BASE restores that run (undo); --prev defaults to BASE.

Patch file:
  {"set": {"feed.pressure_bara": 55, "LP valve.outlet_pressure_bara": 5},
   "add_unit": [{"type": "valve", "name": "Mid valve", "outlet_pressure_bara": 30, "after": "HP separator"}],
   "remove_unit": ["LP separator"]}
Targets are "feed", "model" or a unit name. Values are JSON (numbers, strings).
"""
import argparse, copy, csv, json, sys, io
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_report import generate, stream_data
from run_process import build

UNIT_TYPES = {"separator": [], "valve": ["outlet_pressure_bara"]}


def load_json(path):
    p = Path(path)
    if p.is_dir():
        rj, cj = p / "report.json", p / "case.json"
        p = rj if rj.exists() else cj
    if not p.exists():
        raise ValueError(f"{path} not found")
    return json.load(open(p))


def load_base(path):
    d = load_json(path)
    return d["case"] if "case" in d and "streams" in d else d


def unit_by_name(case, name):
    for u in case["units"]:
        if u["name"] == name:
            return u
    names = ", ".join(u["name"] for u in case["units"])
    raise ValueError(f"no unit named {name!r}. Units: {names}")


def set_path(case, path, value):
    if path == "model":
        case["model"] = value
        return
    if path.startswith("feed."):
        parts = path.split(".")
        node = case["feed"]
        for k in parts[1:-1]:
            if k not in node:
                raise ValueError(f"unknown field {path!r}")
            node = node[k]
        key = parts[-1]
        if key not in node and parts[1:-1] != ["composition_mol"]:
            raise ValueError(f"unknown field {path!r}. Feed fields: {', '.join(case['feed'])}")
        node[key] = value  # a new component is allowed in composition_mol
        return
    for u in sorted(case["units"], key=lambda u: -len(u["name"])):
        if path.startswith(u["name"] + "."):
            field = path[len(u["name"]) + 1:]
            if field not in u or field in ("type", "name"):
                raise ValueError(f"cannot set {field!r} on {u['name']!r}. Fields: {', '.join(k for k in u if k not in ('type', 'name'))}")
            u[field] = value
            return
    raise ValueError(f"unknown target in {path!r}. Use 'feed.<field>', 'model', or '<unit name>.<field>'")


def apply_patch(case, patch):
    case = copy.deepcopy(case)
    for path, value in patch.get("set", {}).items():
        set_path(case, path, value)
    for name in patch.get("remove_unit", []):
        case["units"].remove(unit_by_name(case, name))
    for spec in patch.get("add_unit", []):
        spec = dict(spec)
        t, name = spec.get("type"), spec.get("name")
        if t not in UNIT_TYPES:
            raise ValueError(f"unit type {t!r} is not supported. Supported: {', '.join(UNIT_TYPES)}")
        if not name or any(u["name"] == name for u in case["units"]):
            raise ValueError(f"unit name {name!r} is missing or already used")
        for need in UNIT_TYPES[t]:
            if need not in spec:
                raise ValueError(f"{t} {name!r} needs {need}")
        after = spec.pop("after", None)
        idx = 0 if after is None else case["units"].index(unit_by_name(case, after)) + 1
        case["units"].insert(idx, spec)
    if not case["units"]:
        raise ValueError("the process has no units left")
    return case


def parse_value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text


def cmd_update(a):
    base = load_base(a.base)
    patch = json.load(open(a.patch)) if a.patch else {}
    for item in a.set or []:
        if "=" not in item:
            raise ValueError(f"--set needs path=value, got {item!r}")
        k, v = item.split("=", 1)
        patch.setdefault("set", {})[k.strip()] = parse_value(v.strip())
    case = apply_patch(base, patch)
    prev = load_json(a.prev or a.base)
    if "streams" not in prev:
        prev = None
    parts = [f"{k}={v}" for k, v in patch.get("set", {}).items()]
    parts += [f"add {x['name']}" for x in patch.get("add_unit", [])]
    parts += [f"remove {x}" for x in patch.get("remove_unit", [])]
    note = a.note or ("; ".join(parts) or "re-solved")
    generate(case, a.outdir, prev, note, a.source)


def fmt_cell(col, v):
    if v is None:
        return ""
    if isinstance(v, float):
        if col == "mass balance error":
            return f"{v:.1e}"
        return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:.4g}"
    return str(v)


def cmd_sweep(a):
    base = load_base(a.base)
    if "=" not in a.vary:
        raise ValueError('--vary needs "path=v1,v2,..."')
    path, vals = a.vary.split("=", 1)
    values = [parse_value(v) for v in vals.split(",") if v.strip()]
    if not values:
        raise ValueError("no values to sweep")
    rows = []
    for v in values:
        case = apply_patch(base, {"set": {path.strip(): v}})
        ps, feed, gas, liq, graph = build(case)
        row = {"value": v, "ok": True, "note": ""}
        try:
            ps.run()
        except Exception as e:
            row.update(ok=False, note=f"solver error: {e}")
            rows.append(row)
            continue
        names = list(case["feed"]["composition_mol"])
        st = {s["label"]: stream_data(s["label"], s["obj"], names) for s in graph["streams"]}
        prods = [s for s in graph["streams"] if s["dst"] is None and s["label"] != "Feed"]
        feed_kg = st["Feed"]["mass_kg_hr"]
        for s in prods:
            row[s["label"] + " (kg/hr)"] = st[s["label"]]["mass_kg_hr"]
        last = st[prods[-1]["label"]]
        row["final liquid T (C)"] = last["T_C"]
        row["mass balance error"] = abs(feed_kg - sum(st[s["label"]]["mass_kg_hr"] for s in prods)) / feed_kg
        for u in graph["nodes"]:
            if u["type"] == "valve":
                ins = [s for s in graph["streams"] if s["dst"] == u["id"]]
                outs = [s for s in graph["streams"] if s["src"] == u["id"]]
                if st[outs[0]["label"]]["P_bara"] > st[ins[0]["label"]]["P_bara"] + 1e-6:
                    row.update(ok=False, note=f"{u['label']} raises pressure")
        rows.append(row)
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    cols = [k for k in rows[0] if k not in ("value", "ok", "note")]
    for r in rows:
        for k in r:
            if k not in ("value", "ok", "note") and k not in cols:
                cols.append(k)
    json.dump({"vary": path, "values": values, "columns": cols, "rows": rows, "base": base}, open(out / "sweep.json", "w"), indent=2)
    with open(out / "sweep.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([path] + cols + ["flag"])
        for r in rows:
            w.writerow([r["value"]] + [r.get(c, "") for c in cols] + [r["note"]])
    tpl = (Path(__file__).resolve().parent / "sweep_template.html").read_text()
    data = json.dumps({"vary": path, "columns": cols, "rows": rows, "name": base["name"]}).replace("</", "<\\/")
    (out / "sweep.html").write_text(tpl.replace("/*SWEEP_JSON*/", data))
    # markdown table for the chat reply
    head = "| " + " | ".join([path] + cols + ["flag"]) + " |"
    print(head)
    print("|" + "---|" * (len(cols) + 2))
    for r in rows:
        cells = [str(r["value"])] + [fmt_cell(c, r.get(c)) for c in cols] + [r["note"]]
        print("| " + " | ".join(cells) + " |")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("update")
    u.add_argument("base"); u.add_argument("outdir")
    u.add_argument("--set", action="append"); u.add_argument("--patch")
    u.add_argument("--prev"); u.add_argument("--note", default=""); u.add_argument("--source", default="")
    s = sub.add_parser("sweep")
    s.add_argument("base"); s.add_argument("outdir"); s.add_argument("--vary", required=True)
    a = ap.parse_args()
    try:
        {"update": cmd_update, "sweep": cmd_sweep}[a.cmd](a)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
