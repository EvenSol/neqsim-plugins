"""Append-only engineering history for an iterative NeqSim study.

Each line of the history file is one JSON event. A ``trial`` event records one
model run: the hypothesis, the decisions, what changed from the parent trial, the
results, the constraint status and the engine and model versions. A ``decision``
event records what was concluded from one or more trials. Every event carries the
SHA-256 of the previous line, so an edited or removed line is detected by ``check``.

    python study_history.py check history.jsonl
    python study_history.py render history.jsonl > HISTORY.md
"""

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

STATUSES = ("feasible", "infeasible", "unknown")
VERDICTS = ("adopt", "reject", "verify", "park")


def _events(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _line(event):
    return json.dumps(event, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _append(path, event):
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    event["previous_sha256"] = hashlib.sha256(lines[-1].encode()).hexdigest() if lines else None
    event["time_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(_line(event) + "\n")
    return event


def file_sha256(*paths):
    """Fingerprint of the model source files, to tie a result to the model that produced it."""
    digest = hashlib.sha256()
    for path in sorted(str(p) for p in paths):
        digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def record_trial(path, *, hypothesis, decisions, status, results, engine, model_sha256,
                 parent=None, fidelity="screening", utilisation=None, reason=None,
                 runtime_s=None, author="agent"):
    """Append one model run and return its event. ``status`` is feasible, infeasible or unknown."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    events = _events(path)
    trials = {e["id"]: e for e in events if e["event"] == "trial"}
    if parent is not None and parent not in trials:
        raise ValueError(f"unknown parent {parent}")
    before = trials[parent]["decisions"] if parent else {}
    changed = {k: [before.get(k), v] for k, v in decisions.items() if before.get(k) != v}
    event = {
        "event": "trial", "id": f"T-{len(trials) + 1:03d}", "parent": parent, "author": author,
        "hypothesis": hypothesis, "fidelity": fidelity, "decisions": decisions,
        "changed": changed if parent else {}, "status": status, "reason": reason,
        "results": results, "utilisation": utilisation or {},
        "engine": engine, "model_sha256": model_sha256, "runtime_s": runtime_s,
    }
    return _append(path, event)


def record_decision(path, *, trials, verdict, rationale, author="agent"):
    """Append the conclusion drawn from one or more trials: adopt, reject, verify or park."""
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {VERDICTS}")
    events = _events(path)
    known = {e["id"] for e in events if e["event"] == "trial"}
    missing = [t for t in trials if t not in known]
    if missing:
        raise ValueError(f"unknown trials {missing}")
    count = sum(e["event"] == "decision" for e in events)
    event = {"event": "decision", "id": f"D-{count + 1:03d}", "trials": list(trials),
             "verdict": verdict, "rationale": rationale, "author": author}
    return _append(path, event)


def check(path):
    """Return a list of problems in the hash chain and the references. Empty means intact."""
    problems = []
    previous = None
    known = set()
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        event = json.loads(line)
        if event.get("previous_sha256") != previous:
            problems.append(f"line {number}: hash chain broken")
        if _line(event) != line:
            problems.append(f"line {number}: not in canonical form")
        if event["event"] == "trial":
            if event["parent"] is not None and event["parent"] not in known:
                problems.append(f"line {number}: parent {event['parent']} not found")
            known.add(event["id"])
        elif any(t not in known for t in event["trials"]):
            problems.append(f"line {number}: decision refers to an unknown trial")
        previous = hashlib.sha256(line.encode()).hexdigest()
    return problems


def best_feasible(path, objective, fidelity=None, maximise=True):
    """Best feasible trial by one result key. Unknown and infeasible trials never qualify."""
    trials = [e for e in _events(path) if e["event"] == "trial" and e["status"] == "feasible"
              and (fidelity is None or e["fidelity"] == fidelity)]
    if not trials:
        return None
    return (max if maximise else min)(trials, key=lambda e: e["results"][objective])


def render(path, columns=()):
    """Markdown view of the history: one table of trials, then the decisions."""
    events = _events(path)
    trials = [e for e in events if e["event"] == "trial"]
    verdicts = {}
    for event in events:
        if event["event"] == "decision":
            for trial in event["trials"]:
                verdicts[trial] = event["verdict"]
    head = ["Trial", "Parent", "Fidelity", "Changed", "Status", *columns, "Max utilisation", "Verdict"]
    out = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    for t in trials:
        changed = ", ".join(f"{k} {a}→{b}" for k, (a, b) in t["changed"].items())
        changed = changed or ("none (re-run)" if t["parent"] else "start")
        util = t["utilisation"]
        worst = max(util, key=util.get) if util else None
        cells = [t["id"], t["parent"] or "", t["fidelity"], changed, t["status"]]
        for column in columns:
            value = t["results"].get(column)
            cells.append("" if value is None else f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.3g}")
        cells.append(f"{util[worst]:.2f} ({worst})" if worst else (t["reason"] or ""))
        cells.append(verdicts.get(t["id"], ""))
        out.append("| " + " | ".join(str(c) for c in cells) + " |")
    out.append("")
    for event in events:
        if event["event"] == "trial":
            out.append(f"**{event['id']}** hypothesis: {event['hypothesis']}")
        else:
            trials_text = ", ".join(event["trials"])
            out.append(f"**{event['id']}** {event['verdict']} {trials_text}: {event['rationale']}")
        out.append("")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=("check", "render"))
    parser.add_argument("history", type=Path)
    parser.add_argument("--columns", nargs="*", default=[])
    args = parser.parse_args()
    if args.command == "check":
        problems = check(args.history)
        print("\n".join(problems) or "history intact")
        sys.exit(1 if problems else 0)
    print(render(args.history, args.columns))


if __name__ == "__main__":
    main()
