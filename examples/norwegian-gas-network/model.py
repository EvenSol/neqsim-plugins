"""Screening model of the Norwegian gas export trunklines (Gassco system).

Uses only the NeqSim MCP `runPipeline` tool (Beggs-Brill, SRK) through the plugin's
`mcp_stdio.py --batch`. No physics is implemented here. For every trunkline segment the
script computes outlet pressure on a grid of inlet pressures at a fixed flow, then inverts
that curve to find the inlet pressure needed for an assumed delivery pressure. Routes are
chained from the delivery end back to the entry point.

Usage:  python model.py OUTDIR [--pout 70]
Targets NeqSim 3.31.0. See README.md for sources and assumptions.
"""
import json, subprocess, sys, os, argparse
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STDIO = os.path.join(HERE, "..", "..", "plugins", "neqsim", "skills", "neqsim", "scripts", "mcp_stdio.py")

# ASSUMED dry export gas (mole fraction, sums to 1). Not a published Gassco figure.
COMP = {"methane": 0.905, "ethane": 0.055, "propane": 0.015, "i-butane": 0.002,
        "n-butane": 0.003, "n-pentane": 0.0005, "nitrogen": 0.0045, "CO2": 0.015}
T_IN_C = 8.0            # ASSUMED seabed-temperature inlet
ROUGH_M = 5e-6          # ASSUMED internally coated line
# Segment: (id, from, to, length_km, nominal_inch, nameplate MSm3/d)  -- Gassco, see README
SEG = {
 "LLN":  ("Langeled North", "Nyhamna", "Sleipner", 627, 42, 74.7),
 "LLS":  ("Langeled South", "Sleipner", "Easington", 543, 44, 73.8),
 "ZIIA": ("Zeepipe IIA", "Kollsnes", "Sleipner", 299, 40, 77.0),
 "ZEE":  ("Zeepipe", "Sleipner", "Zeebrugge", 813, 40, 42.2),
 "ZIIB": ("Zeepipe IIB", "Kollsnes", "Draupner E", 300, 40, 80.0),
 "EU1":  ("Europipe", "Draupner E", "Dornum", 667, 40, 48.0),
 "EU2":  ("Europipe II", "Kårstø", "Dornum", 660, 42, 73.5),
 "FRA":  ("Franpipe", "Draupner E", "Dunkerque", 840, 42, 54.2),
 "STP":  ("Statpipe", "Draupner S", "Ekofisk", 203, 36, 32.4),
 "NOR":  ("Norpipe", "Ekofisk", "Emden", 431, 36, 34.0),
 "VES":  ("Vesterled", "Heimdal", "St Fergus", 361, 32, 35.0),
}
# Routes, entry -> terminal. Flow = bottleneck nameplate of the chain (mass balance kept).
ROUTES = {
 "Langeled (Nyhamna-Easington)": ["LLN", "LLS"],
 "Zeepipe (Kollsnes-Zeebrugge)": ["ZIIA", "ZEE"],
 "Europipe II (Kårstø-Dornum)": ["EU2"],
 "Europipe I via Zeepipe IIB (Kollsnes-Dornum)": ["ZIIB", "EU1"],
 "Franpipe via Zeepipe IIB (Kollsnes-Dunkerque)": ["ZIIB", "FRA"],
 "Statpipe+Norpipe (Draupner S-Emden)": ["STP", "NOR"],
 "Vesterled (Heimdal-St Fergus)": ["VES"],
}
def id_m(inch):
    wall = 0.025 if inch >= 40 else 0.020 if inch >= 32 else 0.016   # ASSUMED wall
    return inch * 0.0254 - 2 * wall

def case(seg, flow, pin):
    _, _, _, km, inch, _ = SEG[seg]
    return {"pipelineJson": {"components": COMP, "model": "SRK", "temperature_C": T_IN_C,
            "pressure_bara": float(pin), "flowRate": {"value": flow * 1e6, "unit": "Sm3/day"},
            "solver": "beggsBrill", "detailLevel": "SUMMARY",
            "pipe": {"diameter_m": id_m(inch), "length_m": km * 1000.0, "elevation_m": 0,
                     "roughness_m": ROUGH_M, "numberOfIncrements": 20}}}

def run_batch(cases):
    p = subprocess.run([sys.executable, STDIO, "--batch", "runPipeline"], input=json.dumps(cases),
                       capture_output=True, text=True, timeout=3000)
    out = []
    for l in p.stdout.splitlines():
        if l.startswith("{"):
            d = json.loads(l); out.append(json.loads(d["content"][0]["text"]))
    if len(out) != len(cases):
        raise RuntimeError(f"expected {len(cases)} replies, got {len(out)}\n{p.stderr[-800:]}")
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("outdir"); ap.add_argument("--pout", type=float, default=70.0)
    a = ap.parse_args(); os.makedirs(a.outdir, exist_ok=True)
    grid = np.arange(80, 361, 20.0)
    jobs = []   # (seg, flow)
    for r, segs in ROUTES.items():
        f = min(SEG[s][5] for s in segs)
        for s in segs:
            if (s, f) not in jobs: jobs.append((s, f))
        for s in segs:                                   # also nameplate flow of each segment
            if (s, SEG[s][5]) not in jobs: jobs.append((s, SEG[s][5]))
    cases = [case(s, f, p) for s, f in jobs for p in grid]
    res = run_batch(cases)
    curves, i = {}, 0
    for s, f in jobs:
        pts = []
        for p in grid:
            r = res[i]; i += 1
            if r.get("status") == "success":
                d = r["data"]; pts.append((p, d["outletPressure_bara"], d["outletTemperature_C"]))
        curves[(s, f)] = pts
    def pin_for(s, f, pout):
        pts = curves[(s, f)]
        if len(pts) < 2: return None
        po = [x[1] for x in pts]; pi = [x[0] for x in pts]
        if pout < min(po) or pout > max(po): return None
        return float(np.interp(pout, po, pi))
    def pout_at(s, f, pin):
        pts = curves[(s, f)]
        return float(np.interp(pin, [x[0] for x in pts], [x[1] for x in pts])) if len(pts) > 1 else None
    rows = []
    for r, segs in ROUTES.items():
        f = min(SEG[s][5] for s in segs); pout = a.pout; legs = []
        for s in reversed(segs):
            pin = pin_for(s, f, pout)
            legs.append((s, pin, pout))
            if pin is None: break
            pout = pin
        rows.append({"route": r, "flow_MSm3d": f, "delivery_bara": a.pout,
                     "legs": [{"seg": SEG[s][0], "length_km": SEG[s][3], "ID_m": round(id_m(SEG[s][4]), 3),
                               "pin_required_bara": None if pi is None else round(pi, 1),
                               "pout_bara": round(po, 1)} for s, pi, po in reversed(legs)],
                     "entry_pressure_required_bara": None if legs[-1][1] is None else round(legs[-1][1], 1)})
    # per-segment table: outlet pressure when inlet at 150 and 200 bara at nameplate flow
    seg_rows = []
    for s, v in SEG.items():
        seg_rows.append({"id": s, "name": v[0], "from": v[1], "to": v[2], "length_km": v[3], "inch": v[4],
                         "ID_m": round(id_m(v[4]), 3), "capacity_MSm3d": v[5],
                         "pin_required_for_%gbar_out" % a.pout: None if pin_for(s, v[5], a.pout) is None else round(pin_for(s, v[5], a.pout), 1),
                         "pout_at_pin200": None if pout_at(s, v[5], 200) is None else round(pout_at(s, v[5], 200), 1)})
    out = {"neqsim": "3.31.0", "tool": "runPipeline", "composition": COMP, "T_in_C": T_IN_C, "roughness_m": ROUGH_M,
           "routes": rows, "segments": seg_rows,
           "failed_points": sum(1 for r in res if r.get("status") != "success"), "total_points": len(res)}
    json.dump(out, open(os.path.join(a.outdir, "results.json"), "w"), indent=1, ensure_ascii=False)
    print(json.dumps(out, indent=1, ensure_ascii=False))
main()
