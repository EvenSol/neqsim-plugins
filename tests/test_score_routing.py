"""The live-run scorer on synthetic runs (no model involved)."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import score_routing_runs as scorer  # noqa: E402


def make(root, name, meta, receipt=None):
    folder = Path(root) / name
    folder.mkdir()
    (folder / "meta.json").write_text(json.dumps(meta))
    if receipt is not None:
        (folder / "workflow_receipt.json").write_text(json.dumps({"workflows": receipt}))


class Scorer(unittest.TestCase):
    def test_arms_are_scored_separately(self):
        with TemporaryDirectory() as root:
            both = [{"id": "pvt-agent", "read": True}, {"id": "fluid-characterization-agent", "read": True}]
            make(root, "a", dict(prompt_id="char-gas", arm="routing", seconds=100, tokens=10, rework=0, correct=True), both)
            make(root, "b", dict(prompt_id="char-gas", arm="routing", seconds=200, tokens=30, rework=1, correct=True),
                 [{"id": "pvt-agent", "read": True}, {"id": "fluid-characterization-agent", "read": False}])
            make(root, "c", dict(prompt_id="char-gas", arm="base", seconds=90, tokens=20, rework=2, correct=False))
            make(root, "d", dict(prompt_id="flash", arm="routing", seconds=5, tokens=1, rework=0, correct=None), [])
            make(root, "e", dict(prompt_id="flash", arm="base", seconds=4, tokens=1, rework=0, correct=None))
            arms = scorer.score(root)
        self.assertEqual(arms["routing"]["read"], [True, False])
        self.assertEqual(arms["routing"]["over"], 1)
        self.assertEqual(arms["base"]["over"], 0)
        self.assertEqual(sum(arms["base"]["rework"]), 2)
        self.assertEqual(arms["routing"]["correct"], [True, True])


if __name__ == "__main__":
    unittest.main()
