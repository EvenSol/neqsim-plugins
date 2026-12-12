"""Build the figures and the illustrated article from history.jsonl.

    python build_article.py

Writes figures/*.svg and article.html next to this file. Every number in the
charts is read from the recorded history.
"""

import json
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIGURES = HERE / "figures"

INK = "#10293a"
MUTED = "#5b6f7c"
LINE = "#b9c7cf"
WASH = "#eef3f5"
PAPER = "#ffffff"
BLUE = "#257de0"
ORANGE = "#f47230"
CRITICAL = "#dc3c3d"
FONT = "'Archivo Variable', Archivo, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"

LIMIT_NAMES = {
    "export_compressor_power_MW": "Export compressor power",
    "recompression_power_MW": "Recompression power",
    "inlet_separator_K_m_per_s": "Inlet separator gas load",
    "export_oil_rvp_bara": "Export oil RVP",
    "oil_heater_duty_MW": "Oil heater duty",
}


def load():
    events = [json.loads(line) for line in (HERE / "history.jsonl").read_text().splitlines()]
    trials = [e for e in events if e["event"] == "trial"]
    verdict = {}
    for event in events:
        if event["event"] == "decision":
            for trial in event["trials"]:
                verdict[trial] = event["verdict"]
    return events, trials, verdict


def svg(width, height, body, title):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(title)}" font-family="{FONT}">\n'
        f'<rect width="{width}" height="{height}" rx="10" fill="{PAPER}"/>\n{body}\n</svg>\n'
    )


def text(x, y, content, size=13, fill=INK, anchor="start", weight=400, extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}" {extra}>{escape(str(content))}</text>')


ARROW = (f'<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
         f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{INK}"/>'
         f'</marker></defs>')


def figure_process(events):
    steps = [
        ("State a hypothesis", "What should change,", "and why"),
        ("Change the model", "One or two decisions,", "from a parent trial"),
        ("Run NeqSim", "Subsea network,", "then the host process"),
        ("Check every limit", "The whole facility,", "not one unit"),
        ("Decide", "Adopt, reject, verify", "or park"),
    ]
    out = [ARROW]
    box_w, box_h, gap, x0, y0 = 160, 92, 24, 32, 78
    out.append(f'<path d="M{x0 + 4 * (box_w + gap) + box_w / 2} {y0} C {x0 + 4 * (box_w + gap) + box_w / 2} 22, '
               f'{x0 + box_w / 2} 22, {x0 + box_w / 2} {y0 - 3}" fill="none" stroke="{INK}" '
               f'stroke-width="1.5" marker-end="url(#arrow)"/>')
    out.append(text(480, 30, "Next trial builds on what was learned", 13, MUTED, "middle"))
    for i, (name, line1, line2) in enumerate(steps):
        x = x0 + i * (box_w + gap)
        fill = BLUE if i == 2 else PAPER
        ink = PAPER if i == 2 else INK
        sub = "#dbeafc" if i == 2 else MUTED
        out.append(f'<rect x="{x}" y="{y0}" width="{box_w}" height="{box_h}" rx="8" fill="{fill}" '
                   f'stroke="{BLUE if i == 2 else INK}" stroke-width="1.5"/>')
        out.append(text(x + 14, y0 + 26, i + 1, 13, sub, weight=600))
        out.append(text(x + 14, y0 + 48, name, 15, ink, weight=650))
        out.append(text(x + 14, y0 + 67, line1, 12, sub))
        out.append(text(x + 14, y0 + 82, line2, 12, sub))
        if i < 4:
            out.append(f'<line x1="{x + box_w + 3}" y1="{y0 + box_h / 2}" x2="{x + box_w + gap - 3}" '
                       f'y2="{y0 + box_h / 2}" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
        out.append(f'<line x1="{x + box_w / 2}" y1="{y0 + box_h}" x2="{x + box_w / 2}" y2="218" '
                   f'stroke="{LINE}" stroke-width="1.5" stroke-dasharray="3 4"/>')
    out.append(f'<rect x="32" y="218" width="896" height="104" rx="8" fill="{WASH}"/>')
    out.append(text(48, 242, "history.jsonl", 14, INK, weight=650))
    out.append(text(150, 242, "Every trial and decision is appended. Each line carries the hash of the line before it.",
                    13, MUTED))
    shown = events[:8]
    cell_w, cx = 88, 48
    for i, event in enumerate(shown):
        x = cx + i * (cell_w + 10)
        is_trial = event["event"] == "trial"
        label = event["status"] if is_trial else event["verdict"]
        out.append(f'<rect x="{x}" y="258" width="{cell_w}" height="48" rx="6" fill="{PAPER}" '
                   f'stroke="{INK if is_trial else BLUE}" stroke-width="1.2"/>')
        out.append(text(x + 10, 278, event["id"], 13, INK, weight=650))
        out.append(text(x + 10, 296, label, 12, MUTED))
        if i < len(shown) - 1:
            out.append(f'<line x1="{x + cell_w}" y1="282" x2="{x + cell_w + 10}" y2="282" stroke="{INK}" stroke-width="1.5"/>')
    out.append(text(cx + 8 * (cell_w + 10) + 6, 287, f"… {len(events)} events", 13, MUTED))
    return svg(960, 340, "\n".join(out), "The work process: five steps in a loop, each recorded in the history")


def figure_case():
    out = [ARROW]
    out.append(f'<path d="M0 150 H560" stroke="{BLUE}" stroke-width="1.5" stroke-dasharray="2 5" opacity="0.6"/>')
    out.append(text(24, 143, "Sea surface", 12, MUTED))
    out.append(f'<rect x="0" y="330" width="600" height="50" fill="{WASH}"/>')
    out.append(text(24, 362, "Seabed, 350 m. Reservoir 2500 m below the wellheads.", 12, MUTED))
    wells = [("W1", 60), ("W2", 130), ("W3", 250), ("W4", 320)]
    for name, x in wells:
        out.append(f'<line x1="{x}" y1="330" x2="{x}" y2="300" stroke="{INK}" stroke-width="2"/>')
        out.append(f'<circle cx="{x}" cy="330" r="13" fill="{PAPER}" stroke="{INK}" stroke-width="1.5"/>')
        out.append(text(x, 334.5, name, 11, INK, "middle", 600))
    for name, x in (("Template 1", 95), ("Template 2", 285)):
        out.append(f'<rect x="{x - 55}" y="272" width="110" height="28" rx="5" fill="{PAPER}" stroke="{INK}" stroke-width="1.5"/>')
        out.append(text(x, 291, name, 12, INK, "middle", 600))
    out.append(f'<path d="M95 272 V236 H400" fill="none" stroke="{INK}" stroke-width="2"/>')
    out.append(f'<path d="M285 272 V252 H400" fill="none" stroke="{INK}" stroke-width="2"/>')
    out.append(text(170, 229, "4 km", 12, MUTED))
    out.append(text(330, 268, "7 km", 12, MUTED))
    out.append(f'<rect x="400" y="226" width="54" height="34" rx="5" fill="{PAPER}" stroke="{INK}" stroke-width="1.5"/>')
    out.append(text(427, 248, "PLEM", 12, INK, "middle", 600))
    out.append(f'<path d="M454 243 H548 V112 H600" fill="none" stroke="{BLUE}" stroke-width="4"/>')
    out.append(text(460, 284, "Trunkline 8 km", 12, BLUE, weight=600))
    out.append(text(460, 300, "diameter is a decision", 12, MUTED))
    out.append(text(538, 190, "Riser", 12, MUTED, "end"))
    out.append(f'<rect x="600" y="28" width="336" height="324" rx="10" fill="{WASH}"/>')
    out.append(text(616, 52, "Existing host", 15, INK, weight=650))
    out.append(text(716, 52, "450 t/h already in production", 12, MUTED))

    def unit(x, y, w, name, sub=None, h=40):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{PAPER}" stroke="{INK}" stroke-width="1.5"/>')
        out.append(text(x + w / 2, y + (17 if sub else h / 2 + 4.5), name, 12, INK, "middle", 600))
        if sub:
            out.append(text(x + w / 2, y + 32, sub, 11, MUTED, "middle"))

    unit(616, 92, 96, "Inlet separator", "arrival pressure")
    unit(616, 172, 96, "Second stage", "pressure, heater")
    unit(616, 252, 96, "Third stage", "1.8 bara")
    for y in (132, 212):
        out.append(f'<line x1="664" y1="{y}" x2="664" y2="{y + 37}" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
    out.append(f'<line x1="664" y1="292" x2="664" y2="326" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
    out.append(text(664, 343, "Export oil", 12, INK, "middle", 650))
    unit(752, 252, 84, "LP", "recompressor")
    unit(752, 172, 84, "MP", "recompressor")
    unit(752, 92, 84, "Export", "compressor")
    out.append(f'<line x1="712" y1="272" x2="749" y2="272" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
    out.append(f'<line x1="712" y1="192" x2="749" y2="192" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
    out.append(f'<line x1="712" y1="112" x2="749" y2="112" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
    for y in (252, 172):
        out.append(f'<line x1="794" y1="{y}" x2="794" y2="{y - 37}" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
    out.append(f'<line x1="836" y1="112" x2="868" y2="112" stroke="{INK}" stroke-width="1.5" marker-end="url(#arrow)"/>')
    out.append(text(872, 108, "Gas export", 12, INK, weight=650))
    out.append(text(872, 124, "150 bara", 11, MUTED))
    limits = [(752, 80, "limit 5.5 MW"), (846, 196, "limit 6.2 MW"), (846, 212, "LP + MP"),
              (616, 80, "limit K 0.11 m/s"), (716, 343, "RVP limit 0.83 bara")]
    for x, y, label in limits:
        out.append(text(x, y, label, 11, "#b4460f", weight=600))
    return svg(960, 380, "\n".join(out),
               "The case: four subsea wells through two templates, a PLEM, a trunkline and a riser into an existing host")


def figure_trials(trials, verdict):
    left, right, top, bottom = 76, 936, 86, 372
    low, high = 17500.0, 22000.0
    n = len(trials)

    def px(i):
        return left + 20 + i * (right - left - 40) / (n - 1)

    def py(v):
        return bottom - (v - low) / (high - low) * (bottom - top)

    out = []
    legend = [("feasible", "Meets every host limit"), ("parked", "Feasible but set aside"),
              ("infeasible", "Breaks a host limit"), ("unknown", "No result: solver did not converge")]

    def mark(kind, x, y, label=""):
        tip = f"<title>{escape(label)}</title>" if label else ""
        if kind == "feasible":
            return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6" fill="{BLUE}" stroke="{PAPER}" stroke-width="2">{tip}</circle>'
        if kind == "parked":
            return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{PAPER}" stroke="{BLUE}" stroke-width="2">{tip}</circle>'
        if kind == "infeasible":
            return (f'<g stroke="{CRITICAL}" stroke-width="2.5" stroke-linecap="round">{tip}'
                    f'<rect x="{x - 9:.1f}" y="{y - 9:.1f}" width="18" height="18" fill="{PAPER}" stroke="none" opacity="0.01"/>'
                    f'<line x1="{x - 5:.1f}" y1="{y - 5:.1f}" x2="{x + 5:.1f}" y2="{y + 5:.1f}"/>'
                    f'<line x1="{x - 5:.1f}" y1="{y + 5:.1f}" x2="{x + 5:.1f}" y2="{y - 5:.1f}"/></g>')
        return (f'<rect x="{x - 5:.1f}" y="{y - 5:.1f}" width="10" height="10" fill="{PAPER}" stroke="{MUTED}" '
                f'stroke-width="2" transform="rotate(45 {x:.1f} {y:.1f})">{tip}</rect>')

    lx = left
    for kind, label in legend:
        out.append(mark(kind, lx + 7, 28))
        out.append(text(lx + 20, 32.5, label, 12.5, INK))
        lx += 34 + len(label) * 6.6
    spans = []
    for i, trial in enumerate(trials):
        if spans and spans[-1][0] == trial["fidelity"]:
            spans[-1][2] = i
        else:
            spans.append([trial["fidelity"], i, i])
    for fidelity, a, b in spans:
        x1, x2 = px(a) - 14, px(b) + 14
        if fidelity == "verification":
            out.append(f'<rect x="{x1:.1f}" y="{top - 26}" width="{x2 - x1:.1f}" height="{bottom - top + 26}" fill="{WASH}"/>')
        if b - a >= 2:
            name = "Screening, fixed 60 °C" if fidelity == "screening" else "Verification"
            out.append(text((x1 + x2) / 2, top - 9, name, 12.5, MUTED, "middle", 600))
    for value in range(18000, 22001, 1000):
        y = py(value)
        out.append(f'<line x1="{left}" y1="{y:.1f}" x2="{right}" y2="{y:.1f}" stroke="{LINE}" stroke-width="1" opacity="0.6"/>')
        out.append(text(left - 10, y + 4, f"{value:,}".replace(",", " "), 12, MUTED, "end"))
    out.append(text(left - 60, top - 30, "Export oil, Sm3/d", 12, MUTED))
    for fidelity in ("screening", "verification"):
        path = [(px(i), py(t["results"]["export_oil_Sm3_per_d"])) for i, t in enumerate(trials)
                if t["fidelity"] == fidelity and (verdict.get(t["id"]) == "adopt" or t["id"] in ("T-001", "T-024"))]
        if len(path) > 1:
            d = f"M{path[0][0]:.1f} {path[0][1]:.1f}" + "".join(f" H{x:.1f} V{y:.1f}" for x, y in path[1:])
            out.append(f'<path d="{d}" fill="none" stroke="{BLUE}" stroke-width="2" opacity="0.55"/>')
    for i, trial in enumerate(trials):
        oil = trial["results"].get("export_oil_Sm3_per_d")
        kind = trial["status"]
        if kind == "feasible" and verdict.get(trial["id"]) == "park":
            kind = "parked"
        y = py(oil) if oil is not None else bottom - 12
        changed = ", ".join(f"{k} {a} to {b}" for k, (a, b) in trial["changed"].items()) or "no change"
        tip = f"{trial['id']} ({trial['fidelity']}): {changed}. " + (
            f"{oil:,.0f} Sm3/d, {trial['status']}" if oil is not None else "no result")
        out.append(mark(kind, px(i), y, tip))
        if i % 2 == 0 or i == n - 1:
            out.append(text(px(i), bottom + 18, int(trial["id"][2:]), 11.5, MUTED, "middle"))
    out.append(text((left + right) / 2, bottom + 38, "Trial number, in the order run", 12, MUTED, "middle"))
    by_id = {t["id"]: (px(i), t) for i, t in enumerate(trials)}

    def note(trial_id, label, dx, dy, anchor="start"):
        x, trial = by_id[trial_id]
        oil = trial["results"].get("export_oil_Sm3_per_d")
        y = py(oil) if oil is not None else bottom - 12
        full = label if oil is None else f"{label} {oil:,.0f}".replace(",", " ")
        out.append(text(x + dx, y + dy, full, 12.5, INK, anchor, 600))

    note("T-001", "Reference", -4, 22)
    note("T-002", "40 bara arrival", 10, -8)
    note("T-008", "No result", 0, -14, "middle")
    note("T-018", "Best screening design", 0, -14, "end")
    note("T-024", "Verified reference", 8, 24, "middle")
    note("T-026", "Recommended", -8, -14, "end")
    return svg(960, 420, "\n".join(out), "Export oil for each of the 27 trials, by status and model fidelity")


def figure_local(trials):
    by_id = {t["id"]: t for t in trials}
    ref, low = by_id["T-001"], by_id["T-002"]
    gain = low["results"]["tie_in_rate_kg_per_h"] / ref["results"]["tie_in_rate_kg_per_h"] - 1
    left, right, top = 236, 900, 96
    scale = (right - left) / 1.8
    out = []
    out.append(f'<rect x="{left}" y="22" width="12" height="12" rx="3" fill="{BLUE}"/>')
    out.append(text(left + 18, 33, "Reference, 70 bara arrival", 12.5))
    out.append(f'<rect x="{left + 200}" y="22" width="12" height="12" rx="3" fill="{ORANGE}"/>')
    out.append(text(left + 218, 33, f"40 bara arrival: well rate up {gain:.0%}", 12.5))
    for tick in (0, 0.5, 1.0, 1.5):
        x = left + tick * scale
        out.append(f'<line x1="{x:.1f}" y1="{top - 14}" x2="{x:.1f}" y2="{top + 5 * 52 - 8}" stroke="{LINE}" '
                   f'stroke-width="{1.5 if tick == 1 else 1}" opacity="{1 if tick == 1 else 0.6}" '
                   f'{"stroke-dasharray=\'5 4\'" if tick == 1 else ""}/>')
        out.append(text(x, top + 5 * 52 + 10, f"{tick:.0%}", 12, MUTED, "middle"))
    x_limit = left + scale
    out.append(text(x_limit, top - 22, "Host limit", 12.5, INK, "middle", 650))
    out.append(text((left + right) / 2, top + 5 * 52 + 30, "Share of the host limit used", 12, MUTED, "middle"))
    for row, (key, name) in enumerate(LIMIT_NAMES.items()):
        y = top + row * 52
        out.append(text(left - 14, y + 20, name, 13, INK, "end"))
        for j, (trial, colour) in enumerate(((ref, BLUE), (low, ORANGE))):
            value = trial["utilisation"][key]
            width = max(value * scale, 2)
            by = y + j * 16
            out.append(f'<path d="M{left} {by} h{width - 4:.1f} a4 4 0 0 1 4 4 v6 a4 4 0 0 1 -4 4 h-{width - 4:.1f} z" '
                       f'fill="{colour}"><title>{escape(name)}, {trial["id"]}: {value:.0%} of the limit</title></path>')
            out.append(text(left + width + 6, by + 11.5, f"{value:.0%}", 12, INK,
                            weight=650 if value > 1 else 400))
    return svg(960, 410, "\n".join(out),
               "Use of each host limit at the reference and at 40 bara arrival pressure")


def figure_fidelity(trials):
    by_id = {t["id"]: t["results"].get("export_oil_Sm3_per_d") for t in trials}
    rows = [
        ("Screening", "fixed 60 °C, about 15 s", by_id["T-001"], [("Best design, 64 bara", by_id["T-018"])]),
        ("Verification", "compositional, heat loss, about 80 s", by_id["T-024"],
         [("Same design", by_id["T-025"]), ("60 bara", by_id["T-026"])]),
    ]
    left, right = 270, 900
    low, high = 17500.0, 22000.0

    def px(v):
        return left + (v - low) / (high - low) * (right - left)

    out = []
    for value in range(18000, 22001, 1000):
        out.append(f'<line x1="{px(value):.1f}" y1="40" x2="{px(value):.1f}" y2="214" stroke="{LINE}" opacity="0.6"/>')
        out.append(text(px(value), 232, f"{value:,}".replace(",", " "), 12, MUTED, "middle"))
    out.append(text((left + right) / 2, 252, "Export oil, Sm3/d", 12, MUTED, "middle"))
    for i, (name, sub, reference, designs) in enumerate(rows):
        y = 84 + i * 86
        out.append(text(28, y - 2, name, 14, INK, weight=650))
        out.append(text(28, y + 16, sub, 12, MUTED))
        out.append(f'<line x1="{px(reference):.1f}" y1="{y}" x2="{px(designs[-1][1]):.1f}" y2="{y}" stroke="{BLUE}" stroke-width="2"/>')
        out.append(f'<circle cx="{px(reference):.1f}" cy="{y}" r="6" fill="{PAPER}" stroke="{BLUE}" stroke-width="2">'
                   f'<title>Reference: {reference:,.0f} Sm3/d</title></circle>')
        out.append(text(px(reference), y + 24, "Reference", 12, MUTED, "middle"))
        for label, value in designs:
            out.append(f'<circle cx="{px(value):.1f}" cy="{y}" r="6" fill="{BLUE}" stroke="{PAPER}" stroke-width="2">'
                       f'<title>{escape(label)}: {value:,.0f} Sm3/d</title></circle>')
            last = (label, value) == designs[-1]
            out.append(text(px(value), y - 13, f"+{value / reference - 1:.1%}", 13, INK,
                            "start" if last and len(designs) > 1 else "middle", 650))
            out.append(text(px(value), y + 24, label, 12, MUTED,
                            "start" if last and len(designs) > 1 else ("end" if len(designs) > 1 else "middle")))
    return svg(960, 268, "\n".join(out), "Gain over the reference at the screening and verification fidelities")


POSSIBILITIES = [
    ("A team of specialist agents",
     "Wells, separation, compression and export quality each get an agent, with a lead that scores the whole "
     "facility. They share one history, which already records the author of every trial.",
     "Not built"),
    ("Screen wide, verify narrow",
     "A surrogate trained on NeqSim runs can test thousands of designs. The leading ones go back to the full "
     "model, and the history keeps both kinds of run apart.",
     "Builds on surrogate-study-agent, neqsim-active-learning-surrogate"),
    ("An optimiser inside the loop",
     "Once the agent has found the active limits, a bounded search can close the last few percent.",
     "Builds on neqsim-agentic-process-optimization"),
    ("Cost in the objective",
     "The recommended design uses a larger trunkline. With equipment and line cost in each trial, the gain "
     "is weighed against what it costs.",
     "Builds on neqsim-equipment-cost-estimation"),
    ("Flow assurance as limits",
     "Hydrate margin at arrival, corrosion and minimum flow become limits beside compressor power.",
     "Builds on neqsim-hydrate-screening, tie-in-screening-agent"),
    ("Drawings of the adopted design",
     "The adopted trial is a complete model state, so a flow diagram or P&ID can be generated from it.",
     "Builds on drawio-pfd, dexpi-validation"),
    ("A study that stays alive",
     "When the fluid, the host limits or NeqSim itself change, the recorded trials can be re-run and compared.",
     "Builds on neqsim-continuous-task-improvement"),
    ("Test cases for NeqSim",
     "Every trial marked unknown is a reproducible input where a solver failed. They are ready-made "
     "regression cases for the engine.",
     "Not built"),
]


def article(figures, trials, events):
    by_id = {t["id"]: t for t in trials}
    oil = {k: v["results"].get("export_oil_Sm3_per_d") for k, v in by_id.items()}
    decisions = sum(e["event"] == "decision" for e in events)
    minutes = sum(t["runtime_s"] or 0 for t in trials) / 60
    gain = oil["T-026"] / oil["T-024"] - 1
    cards = "\n".join(
        f'<li><h3>{escape(title)}</h3><p>{escape(body)}</p><p class="basis">{escape(basis)}</p></li>'
        for title, body, basis in POSSIBILITIES)
    version = trials[-1]["engine"]["neqsim"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>An agent runs a tie-in study with NeqSim</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fontsource-variable/archivo/index.css">
<style>
:root {{ color-scheme: light; --ink: {INK}; --muted: {MUTED}; --line: {LINE}; --wash: {WASH}; --blue: {BLUE}; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--wash); color: var(--ink); font-family: {FONT};
  font-size: 1.0625rem; line-height: 1.6; }}
main {{ max-width: 68rem; margin: 0 auto; padding: 0 1.5rem 5rem; }}
header {{ padding: 4.5rem 0 2rem; max-width: 46rem; }}
h1 {{ font-size: clamp(2.2rem, 5.2vw, 3.6rem); line-height: 1.04; font-weight: 300;
  font-stretch: 112%; letter-spacing: -0.02em; margin: 0 0 1.4rem; }}
header p {{ font-size: 1.25rem; line-height: 1.5; margin: 0; color: var(--muted); }}
section {{ margin-top: 4.5rem; }}
h2 {{ font-size: 1.7rem; line-height: 1.2; font-weight: 600; letter-spacing: -0.01em;
  margin: 0 0 0.8rem; max-width: 40rem; }}
section > p, section > ol, section > ul.plain {{ max-width: 42rem; }}
figure {{ margin: 1.8rem 0 0; }}
figure svg {{ display: block; width: 100%; height: auto; border-radius: 10px; }}
figcaption {{ font-size: 0.9rem; color: var(--muted); margin-top: 0.6rem; max-width: 42rem; }}
.facts {{ display: flex; flex-wrap: wrap; gap: 0.6rem 2.6rem; margin: 2.2rem 0 0; padding: 0; list-style: none; }}
.facts li {{ font-size: 0.95rem; color: var(--muted); }}
.facts b {{ display: block; font-size: 1.5rem; font-weight: 600; color: var(--ink); }}
.cards {{ list-style: none; padding: 0; margin: 1.8rem 0 0; display: grid;
  grid-template-columns: repeat(auto-fit, minmax(17rem, 1fr)); gap: 0; border-top: 1.5px solid var(--ink); }}
.cards li {{ padding: 1.2rem 1.4rem 1.2rem 0; border-bottom: 1px solid var(--line); }}
.cards h3 {{ font-size: 1.05rem; margin: 0 0 0.3rem; font-weight: 650; }}
.cards p {{ margin: 0; font-size: 0.95rem; line-height: 1.5; }}
.cards .basis {{ margin-top: 0.5rem; color: var(--blue); font-size: 0.85rem; font-weight: 600; }}
code {{ font-size: 0.9em; background: #fff; padding: 0.1em 0.35em; border-radius: 4px; }}
footer {{ margin-top: 4.5rem; padding-top: 1.2rem; border-top: 1.5px solid var(--ink);
  font-size: 0.9rem; color: var(--muted); max-width: 42rem; }}
a {{ color: var(--blue); }}
a:focus-visible {{ outline: 2px solid var(--blue); outline-offset: 2px; }}
</style>
</head>
<body>
<main>
<header>
<h1>An agent runs a tie-in study with NeqSim, and keeps the record</h1>
<p>Four new subsea wells, one existing host and five host limits. An AI agent proposed each design,
NeqSim calculated it, and every trial and decision was written to an append-only history.</p>
<ul class="facts">
<li><b>{len(trials)}</b>trials</li>
<li><b>{decisions}</b>recorded decisions</li>
<li><b>{minutes:.0f} min</b>of model time</li>
<li><b>+{gain:.1%}</b>export oil, verified</li>
</ul>
</header>

<figure>{figures["case"]}
<figcaption>The synthetic case. Blue marks what the agent may change. Orange marks the limits of the
existing host. NeqSim {escape(version)} solves the subsea network and the host process for each trial.</figcaption>
</figure>

<section>
<h2>How the work runs</h2>
<p>The agent works the way an engineer does in a study, in small recorded steps. It writes down what it
expects before each run and what it concludes after. A run that fails to converge is recorded as no
result. It is never treated as a bad design or a good one.</p>
<figure>{figures["process"]}
<figcaption>Each pass through the loop adds one trial to the history. Decisions refer to the trials they
rest on. A changed or removed line breaks the hash chain and is detected.</figcaption>
</figure>
</section>

<section>
<h2>What the record shows</h2>
<p>The reference gives {oil["T-001"]:,.0f} Sm3/d. Lower arrival pressure brings more flow from the wells
but overloads the export compressor. A larger trunkline, a colder second stage and a lower second-stage
pressure add oil within the limits. The best screening design reaches {oil["T-018"]:,.0f} Sm3/d.</p>
<figure>{figures["trials"]}
<figcaption>All {len(trials)} trials in the order they were run. The line follows the adopted designs.
Hover a mark for its change and result. Verification trials 20 to 23 were set aside because heat loss was
missing from the model, and were repeated as trials 24 to 26. Trial 27 repeats the best screening design
under the final model.</figcaption>
</figure>
</section>

<section>
<h2>A local gain that fails the host</h2>
<p>Seen from the seabed, the best move is the lowest arrival pressure. Seen from the host, it is the
worst design in the study. The agent scored every trial on the whole facility, so the design was
rejected in the first round.</p>
<figure>{figures["local"]}
<figcaption>Trial T-002 against the reference T-001. Two of five host limits are exceeded at 40 bara.</figcaption>
</figure>
</section>

<section>
<h2>Screening finds the direction, verification sets the number</h2>
<p>The fast model ranks the designs correctly, but its optimum is not the verified optimum. At the
higher fidelity the compressor has spare capacity, so arrival pressure can go 4 bar lower. The verified
gain is {gain:.1%}, against {oil["T-018"] / oil["T-001"] - 1:.1%} in screening.</p>
<figure>{figures["fidelity"]}
<figcaption>Gain over the reference at each fidelity. The two fidelities also disagree on the absolute
rate by 27 to 28%, which is not yet explained.</figcaption>
</figure>
</section>

<section>
<h2>What this opens up</h2>
<p>The example is small on purpose. The same loop and the same record carry further, and most of the
parts already exist as NeqSim agents and skills.</p>
<ul class="cards">
{cards}
</ul>
</section>

<section>
<h2>What is still open</h2>
<ul class="plain">
<li>The verification model gives a 27 to 28% lower tie-in rate than screening, and temperature explains
only about 2% of it. Neither model has been compared with field data.</li>
<li>The network solver did not converge at 63 bara arrival pressure.</li>
<li>All data are synthetic. Compressors have no performance maps, and cost is not modelled.</li>
<li>The agent chose trials by reasoning over earlier results. The search is not exhaustive.</li>
</ul>
</section>

<footer>
<p>Built from <code>history.jsonl</code> by <code>build_article.py</code> in
<code>examples/tie-in-engineering-history</code> of the NeqSim plugins repository. The full record is in
<code>HISTORY.md</code>. Screening exercise only, not a design basis.</p>
</footer>
</main>
</body>
</html>
"""


def main():
    events, trials, verdict = load()
    figures = {
        "case": figure_case(),
        "process": figure_process(events),
        "trials": figure_trials(trials, verdict),
        "local": figure_local(trials),
        "fidelity": figure_fidelity(trials),
    }
    FIGURES.mkdir(exist_ok=True)
    for name, content in figures.items():
        (FIGURES / f"{name}.svg").write_text(content, encoding="utf-8")
    (HERE / "article.html").write_text(article(figures, trials, events), encoding="utf-8")


if __name__ == "__main__":
    main()
