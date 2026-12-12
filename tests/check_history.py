"""Verify the study history tool and that the recorded tie-in history reproduces."""

import json
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/tie-in-engineering-history"
sys.path.insert(0, str(ROOT / "plugins/neqsim-session/skills/neqsim-session/scripts"))
sys.path.insert(0, str(EXAMPLE))

import study_history as history  # noqa: E402


def check_tool():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "history.jsonl"
        common = {"engine": {"neqsim": "x"}, "model_sha256": "0" * 64}
        first = history.record_trial(path, hypothesis="reference", decisions={"p": 70.0},
                                     status="feasible", results={"oil": 10.0}, **common)
        second = history.record_trial(path, hypothesis="lower p", decisions={"p": 60.0},
                                      parent=first["id"], status="unknown", reason="not converged",
                                      results={"oil": 99.0}, **common)
        history.record_decision(path, trials=[second["id"]], verdict="park", rationale="no result")
        assert second["changed"] == {"p": [70.0, 60.0]}
        assert history.check(path) == []
        # An unknown trial is never the best design, whatever number it carries.
        assert history.best_feasible(path, "oil")["id"] == first["id"]
        assert "T-002" in history.render(path, ["oil"])
        for bad in ({"status": "ok"}, {"parent": "T-009"}):
            arguments = {"hypothesis": "h", "decisions": {}, "status": "feasible", "results": {},
                         **common, **bad}
            try:
                history.record_trial(path, **arguments)
            except ValueError:
                continue
            raise AssertionError(f"accepted {bad}")
        lines = path.read_text().splitlines()
        path.write_text("\n".join([lines[0].replace("10.0", "11.0"), *lines[1:]]) + "\n")
        assert history.check(path), "edited line not detected"
        path.write_text("\n".join([lines[0], lines[2]]) + "\n")
        assert history.check(path), "removed line not detected"


def check_example():
    path = EXAMPLE / "history.jsonl"
    assert history.check(path) == []
    events = [json.loads(line) for line in path.read_text().splitlines()]
    trials = {e["id"]: e for e in events if e["event"] == "trial"}
    assert all(e["results"].get("export_oil_Sm3_per_d") is None
               for e in trials.values() if e["status"] == "unknown")
    assert (EXAMPLE / "HISTORY.md").read_text() == history.render(
        path, ["export_oil_Sm3_per_d", "tie_in_rate_kg_per_h"]) + "\n"

    import build_article

    events, all_trials, verdict = build_article.load()
    figure = build_article.figure_trials(all_trials, verdict)
    assert (EXAMPLE / "figures/trials.svg").read_text(encoding="utf-8") == figure, "run build_article.py"

    import tie_in_case
    from trial import flat_results

    recorded = trials["T-027"]
    assert recorded["model_sha256"] == history.file_sha256(EXAMPLE / "tie_in_case.py")
    record = tie_in_case.evaluate(recorded["decisions"], recorded["fidelity"])
    assert record["status"] == recorded["status"] == "feasible"
    results = flat_results(record)
    for key, value in recorded["results"].items():
        assert math.isclose(results[key], value, rel_tol=1e-3, abs_tol=1e-6), (key, results[key], value)
    best = history.best_feasible(path, "export_oil_Sm3_per_d", fidelity="verification")
    assert best["id"] == "T-026"
    print("history reproduces:", recorded["id"], results["export_oil_Sm3_per_d"])


if __name__ == "__main__":
    check_tool()
    check_example()
