"""Solve a case.json and write a process report (report.json + report.html).

  python make_report.py case.json OUTDIR [--prev OLD/report.json] [--note TEXT] [--source TEXT]

With --prev the report shows what changed in the model, which stream values
moved (with the earlier value), and keeps the run history.
"""
import json, sys, hashlib, platform, argparse
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_process import build

TOL = 1e-6
COMPONENT_ORDER = None


def flatten(obj, prefix=""):
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}.{k}" if prefix else k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            name = v.get("name") if isinstance(v, dict) else None
            out.update(flatten(v, f"{prefix}[{name or i}]"))
    else:
        out[prefix] = obj
    return out


def case_changes(old, new):
    lines = []
    ou = {u["name"]: u for u in old.get("units", [])}
    nu = {u["name"]: u for u in new.get("units", [])}
    for n in nu:
        if n not in ou:
            extra = ", ".join(f"{k}={v}" for k, v in nu[n].items() if k not in ("type", "name"))
            lines.append(f"unit added: {n} ({nu[n]['type']}{', ' + extra if extra else ''})")
    for n in ou:
        if n not in nu:
            lines.append(f"unit removed: {n} ({ou[n]['type']})")
    oo = [u["name"] for u in old.get("units", []) if u["name"] in nu]
    nn = [u["name"] for u in new.get("units", []) if u["name"] in ou]
    if oo != nn:
        lines.append("unit order changed: " + " \u2192 ".join(u["name"] for u in new["units"]))
    a = flatten({k: v for k, v in old.items() if k != "units"})
    b = flatten({k: v for k, v in new.items() if k != "units"})
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            if k not in a:
                lines.append(f"{k}: added ({b[k]})")
            elif k not in b:
                lines.append(f"{k}: removed (was {a[k]})")
            else:
                lines.append(f"{k}: {a[k]} \u2192 {b[k]}")
    for n in nu:
        if n in ou:
            fa, fb = flatten(ou[n]), flatten(nu[n])
            for k in sorted(set(fa) | set(fb)):
                if fa.get(k) != fb.get(k):
                    lines.append(f"{n}.{k}: {fa.get(k)} \u2192 {fb.get(k)}")
    return lines


def stream_data(label, st, names):
    fluid = st.getFluid()
    try:
        vap = float(fluid.getPhase("gas").getBeta()) if fluid.hasPhaseType("gas") else 0.0
    except Exception:
        vap = None
    comp = {n: float(fluid.getComponent(n).getz()) * 100.0 for n in names}
    return {
        "label": label,
        "T_C": float(st.getTemperature("C")),
        "P_bara": float(st.getPressure("bara")),
        "mass_kg_hr": float(st.getFlowRate("kg/hr")),
        "vapour_frac": vap,
        "comp_mol_pct": comp,
        "_H": float(fluid.getEnthalpy()),
    }


def equipment_pre(graph, streams, meta_streams):
    out = []
    for n in graph["nodes"]:
        ins = [s for s, m in zip(streams, meta_streams) if m["dst"] == n["id"]]
        outs = [s for s, m in zip(streams, meta_streams) if m["src"] == n["id"]]
        out.append({"name": n["label"], "type": n["type"],
                    "dP_bar": (ins[0]["P_bara"] - outs[-1]["P_bara"]) if ins and outs else None})
    return out


def generate(case, outdir, prev=None, note="", source=""):
    """Solve `case` (dict), write outdir/{case.json,report.json,report.html}, return the report."""
    class a:  # keep the body below unchanged
        pass
    a.outdir, a.note, a.source = outdir, note, source

    ps, feed, gas, liq, graph = build(case)
    warnings = []
    try:
        ps.run()
        solved = True
    except Exception as e:  # report the failure, do not hide it
        solved = False
        warnings.append(f"Solver error: {e}")

    names = list(case["feed"]["composition_mol"])
    streams = [stream_data(s["label"], s["obj"], names) for s in graph["streams"]]
    by_label = {s["label"]: s for s in streams}
    meta_streams = [{"label": s["label"], "src": s["src"], "dst": s["dst"]} for s in graph["streams"]]

    feed_s = by_label["Feed"]
    products = [s for s, m in zip(streams, meta_streams) if m["dst"] is None and m["label"] != "Feed"]
    mass_err = abs(feed_s["mass_kg_hr"] - sum(p["mass_kg_hr"] for p in products)) / feed_s["mass_kg_hr"]
    h_in = feed_s["_H"]
    h_out = sum(p["_H"] for p in products)
    energy_err = abs(h_in - h_out) / max(abs(h_in), 1e-12)
    for s in streams:
        s.pop("_H")

    for s in streams:
        if abs(sum(s["comp_mol_pct"].values()) - 100.0) > 1e-3 and s["mass_kg_hr"] > 1e-9:
            warnings.append(f"Composition of {s['label']} does not sum to 100 mol%")
    for e in equipment_pre(graph, streams, meta_streams):
        if e["type"] == "valve" and e["dP_bar"] is not None and e["dP_bar"] < -1e-6:
            warnings.append(f"{e['name']} raises pressure by {-e['dP_bar']:.1f} bar. A valve can only reduce pressure; check its outlet pressure.")
    checks = [
        {"name": "Solver finished", "ok": solved, "value": "yes" if solved else "no"},
        {"name": "Mass balance", "ok": mass_err < TOL, "value": f"{mass_err:.1e} relative"},
        {"name": "Energy balance (adiabatic)", "ok": energy_err < 1e-4, "value": f"{energy_err:.1e} relative"},
        {"name": "Warnings", "ok": not warnings, "value": str(len(warnings))},
    ]
    status = "solved" if all(c["ok"] for c in checks) else "check"

    # equipment summary from the graph
    equipment = []
    for n in graph["nodes"]:
        ins = [s for s, m in zip(streams, meta_streams) if m["dst"] == n["id"]]
        outs = [s for s, m in zip(streams, meta_streams) if m["src"] == n["id"]]
        equipment.append({
            "name": n["label"], "type": n["type"],
            "in": ins[0]["label"] if ins else None,
            "outs": [o["label"] for o in outs],
            "dP_bar": (ins[0]["P_bara"] - outs[-1]["P_bara"]) if ins and outs else None,
            "dT_C": (outs[-1]["T_C"] - ins[0]["T_C"]) if ins and outs else None,
        })

    now = datetime.now(timezone.utc)
    case_sha = hashlib.sha256(json.dumps(case, sort_keys=True).encode()).hexdigest()
    run_no = (prev["meta"]["run"] + 1) if prev else 1
    history = list(prev["history"]) if prev else []
    history.append({
        "run": run_no, "time": now.strftime("%Y-%m-%d %H:%M UTC"), "note": a.note or ("Initial case" if not prev else ""),
        "case_sha": case_sha[:8], "status": status,
        "final_liquid_kg_hr": by_label[meta_streams[-1]["label"]]["mass_kg_hr"],
        "mass_err": mass_err,
    })

    changes, prev_streams = [], {}
    if prev:
        changes = case_changes(prev["case"], case)
        for s in prev["streams"]:
            prev_streams[s["label"]] = s

    report = {
        "meta": {
            "title": case["name"].replace("-", " ").capitalize(), "run": run_no, "generated": now.strftime("%Y-%m-%d %H:%M UTC"),
            "model": case["model"], "engine": "NeqSim 3.31.0 (local JPype)", "python": platform.python_version(),
            "case_sha": case_sha, "source": a.source, "note": a.note,
        },
        "status": status, "checks": checks, "warnings": warnings,
        "case": case, "components": names, "streams": streams, "stream_meta": meta_streams,
        "equipment": equipment, "changes": changes, "prev_streams": prev_streams,
        "prev_run": prev["meta"]["run"] if prev else None, "history": history,
    }
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    json.dump(report, open(out / "report.json", "w"), indent=2)
    tpl = (Path(__file__).resolve().parent / "report_template.html").read_text()
    data = json.dumps(report).replace("</", "<\\/")
    (out / "report.html").write_text(tpl.replace("/*REPORT_JSON*/", data).replace("__TITLE__", case["name"].replace("-", " ").capitalize() + " report"))
    json.dump(case, open(out / "case.json", "w"), indent=2)
    print(f"run {run_no}: status={status} mass_err={mass_err:.2e} energy_err={energy_err:.2e} changes={len(changes)}")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("case")
    ap.add_argument("outdir")
    ap.add_argument("--prev")
    ap.add_argument("--note", default="")
    ap.add_argument("--source", default="")
    a = ap.parse_args()
    try:
        generate(json.load(open(a.case)), a.outdir, json.load(open(a.prev)) if a.prev else None, a.note, a.source)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
