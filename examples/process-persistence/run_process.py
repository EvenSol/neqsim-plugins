"""Build, run and checkpoint a process from case.json.

  python run_process.py run case.json results.json [--save-native proc.neqsim]
  python run_process.py compare results.json results2.json
"""
import json, sys, hashlib, platform
from pathlib import Path


def build(case):
    """Build the flowsheet. Returns (process, feed, gas_streams, last_liquid, graph).

    graph = {"nodes": [{id,type,label}], "streams": [{label,src,dst,obj}]};
    src/dst are node ids, or None for a boundary (feed in, product out).
    """
    from neqsim import jneqsim
    eq = jneqsim.process.equipment
    f = case["feed"]
    if case.get("model") != "SRK":
        raise ValueError(f"model {case.get('model')!r} is not supported by this case format (SRK only)")
    fluid = jneqsim.thermo.system.SystemSrkEos(273.15 + f["temperature_C"], f["pressure_bara"])
    for comp, z in f["composition_mol"].items():
        fluid.addComponent(comp, z)
    fluid.setMixingRule(2)
    ps = jneqsim.process.processmodel.ProcessSystem()
    feed = eq.stream.Stream("feed", fluid)
    feed.setFlowRate(f["flow_kg_hr"], "kg/hr")
    ps.add(feed)
    nodes, streams = [], []
    pending = {"label": "Feed", "src": None, "dst": None, "obj": feed}
    streams.append(pending)
    cur = feed
    gas = []
    for u in case["units"]:
        nodes.append({"id": u["name"], "type": u["type"], "label": u["name"]})
        pending["dst"] = u["name"]
        if u["type"] == "separator":
            s = eq.separator.Separator(u["name"], cur)
            ps.add(s)
            g = eq.stream.Stream(u["name"] + " gas", s.getGasOutStream())
            ps.add(g)
            gas.append(g)
            streams.append({"label": u["name"] + " gas", "src": u["name"], "dst": None, "obj": g})
            cur = eq.stream.Stream(u["name"] + " liquid", s.getLiquidOutStream())
            ps.add(cur)
            pending = {"label": u["name"] + " liquid", "src": u["name"], "dst": None, "obj": cur}
        elif u["type"] == "valve":
            v = eq.valve.ThrottlingValve(u["name"], cur)
            v.setOutletPressure(u["outlet_pressure_bara"])
            ps.add(v)
            cur = v.getOutletStream()
            pending = {"label": u["name"] + " out", "src": u["name"], "dst": None, "obj": cur}
        else:
            raise ValueError("unsupported unit type " + u["type"])
        streams.append(pending)
    return ps, feed, gas, cur, {"nodes": nodes, "streams": streams}


def summarize(case, ps, feed, gas, last_liq):
    from neqsim import jneqsim
    kg = lambda s: s.getFlowRate("kg/hr")
    fin = kg(feed)
    fout = sum(kg(g) for g in gas) + kg(last_liq)
    return {
        "case_name": case["name"],
        "case_sha256": hashlib.sha256(json.dumps(case, sort_keys=True).encode()).hexdigest(),
        "engine": {"neqsim_python": "3.31.0", "python": platform.python_version(), "route": "local JPype"},
        "feed_kg_hr": fin,
        "gas_out_kg_hr": {str(g.getName()): kg(g) for g in gas},
        "final_liquid_kg_hr": kg(last_liq),
        "final_liquid_temperature_C": last_liq.getTemperature("C"),
        "mass_balance_rel_error": abs(fin - fout) / fin,
        "warnings": [],
    }


def main():
    cmd = sys.argv[1]
    if cmd == "run":
        case = json.load(open(sys.argv[2]))
        ps, feed, gas, liq, _graph = build(case)
        ps.run()
        res = summarize(case, ps, feed, gas, liq)
        if "--save-native" in sys.argv:
            path = sys.argv[sys.argv.index("--save-native") + 1]
            ps.save(path)
            res["native_file"] = Path(path).name
        json.dump(res, open(sys.argv[3], "w"), indent=2)
        print(json.dumps(res, indent=2))
    elif cmd == "compare":
        a, b = (json.load(open(p)) for p in sys.argv[2:4])
        bad = 0
        for k in ("feed_kg_hr", "final_liquid_kg_hr", "final_liquid_temperature_C"):
            d = abs(a[k] - b[k]) / max(abs(a[k]), 1e-12)
            print(f"{k}: {a[k]:.6g} vs {b[k]:.6g} rel diff {d:.2e}")
            bad += d > 1e-8
        print("MATCH" if not bad and a["case_sha256"] == b["case_sha256"] else "DIFFERENT")
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
