"""Score live runs of the routing prompt set, arm by arm.

Layout: RUNS/<anything>/meta.json with
  {"prompt_id": "...", "arm": "base" | "routing", "seconds": 0, "tokens": 0, "rework": 0,
   "correct": true | false | null}
and, for the routing arm, RUNS/<anything>/workflow_receipt.json written by route.py.
`rework` is the number of calculations thrown away and redone. `correct` is the blinded
verdict against a reference or checklist (null if not judged). Prints one table.
"""

import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = {p["id"]: p for p in json.loads((ROOT / "tests/fixtures/routing_prompts.json").read_text())["prompts"]}


def read_expected(run, case):
    """Did the run read every expected workflow? None when it has no receipt."""
    path = run / "workflow_receipt.json"
    if not path.exists() or not case["expect"]:
        return None
    read = {w["id"] for w in json.loads(path.read_text())["workflows"] if w["read"]}
    return set(case["expect"]) <= read


def score(runs_dir):
    arms = {}
    for meta_path in sorted(Path(runs_dir).glob("*/meta.json")):
        meta = json.loads(meta_path.read_text())
        case = PROMPTS[meta["prompt_id"]]
        row = arms.setdefault(meta["arm"], {"n": 0, "seconds": [], "tokens": [], "rework": [],
                                            "correct": [], "read": [], "over": 0, "exempt": 0})
        row["n"] += 1
        row["seconds"].append(meta["seconds"])
        row["tokens"].append(meta["tokens"])
        row["rework"].append(meta["rework"])
        if meta.get("correct") is not None:
            row["correct"].append(bool(meta["correct"]))
        got = read_expected(meta_path.parent, case)
        if got is not None and case["class"] == "study":
            row["read"].append(got)
        if case["class"] == "exempt":
            row["exempt"] += 1
            row["over"] += (meta_path.parent / "workflow_receipt.json").exists()
    return arms


def fmt(values, digits=0):
    return "-" if not values else f"{statistics.median(values):.{digits}f}"


def main():
    arms = score(sys.argv[1])
    print(f"{'arm':10} {'runs':>4} {'median s':>9} {'median tok':>11} {'rework/run':>11} {'correct':>8} {'read expected':>14} {'over-routed':>12}")
    for arm, r in sorted(arms.items()):
        correct = f"{sum(r['correct'])}/{len(r['correct'])}" if r["correct"] else "-"
        read = f"{sum(r['read'])}/{len(r['read'])}" if r["read"] else "-"
        rework = f"{sum(r['rework']) / r['n']:.2f}"
        print(f"{arm:10} {r['n']:>4} {fmt(r['seconds']):>9} {fmt(r['tokens']):>11} {rework:>11} {correct:>8} {read:>14} {r['over']}/{r['exempt']:>10}")


if __name__ == "__main__":
    main()
