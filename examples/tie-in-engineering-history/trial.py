"""Run one trial of the tie-in case and append it to history.jsonl.

    python trial.py "hypothesis text" '{"arrival_pressure_bara": 60}' --parent T-001
    python trial.py --decide adopt T-004 "rationale text"
"""

import argparse
import json
import sys
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "plugins/neqsim-session/skills/neqsim-session/scripts"))

import study_history  # noqa: E402

HISTORY = HERE / "history.jsonl"


def flat_results(record):
    results = dict(record.get("host", {}))
    network = record.get("network", {})
    for key in ("tie_in_rate_kg_per_h", "riserbase_pressure_bara", "arrival_temperature_C"):
        if key in network:
            results[key] = network[key]
    for well, rate in network.get("well_rate_kg_per_h", {}).items():
        results[f"rate_{well}_kg_per_h"] = rate
    return {k: round(v, 4) for k, v in results.items()}


def run_trial(hypothesis, changes, parent=None, fidelity="screening"):
    import tie_in_case

    decisions = dict(tie_in_case.DEFAULTS)
    if parent:
        events = [json.loads(line) for line in HISTORY.read_text().splitlines()]
        decisions = next(e["decisions"] for e in events if e.get("id") == parent)
    decisions = {**decisions, **changes}
    record = tie_in_case.evaluate(decisions, fidelity)
    reason = record.get("reason") or ", ".join(record.get("violated", [])) or None
    return study_history.record_trial(
        HISTORY, hypothesis=hypothesis, decisions=record["decisions"], parent=parent,
        fidelity=fidelity, status=record["status"], reason=reason,
        results=flat_results(record),
        utilisation={k: round(v, 3) for k, v in record.get("utilisation", {}).items()},
        engine={"neqsim": version("neqsim")},
        model_sha256=study_history.file_sha256(HERE / "tie_in_case.py"),
        runtime_s=record["runtime_s"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("text", nargs="*")
    parser.add_argument("--parent")
    parser.add_argument("--fidelity", default="screening", choices=("screening", "verification"))
    parser.add_argument("--decide", choices=study_history.VERDICTS)
    args = parser.parse_args()
    if args.decide:
        *trials, rationale = args.text
        event = study_history.record_decision(HISTORY, trials=trials, verdict=args.decide,
                                              rationale=rationale)
        print(event["id"], event["verdict"], ",".join(trials))
        return
    hypothesis, changes = args.text
    event = run_trial(hypothesis, json.loads(changes), args.parent, args.fidelity)
    keys = ("export_oil_Sm3_per_d", "tie_in_rate_kg_per_h", "export_gas_MSm3_per_d")
    print(event["id"], event["status"], event["reason"] or "",
          {k: event["results"].get(k) for k in keys}, event["utilisation"], event["runtime_s"], "s")


if __name__ == "__main__":
    main()
