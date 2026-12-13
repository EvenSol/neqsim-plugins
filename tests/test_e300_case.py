"""Exercise compact E300 cases offline or against the extracted distribution."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/neqsim/skills/neqsim/scripts"
sys.path.insert(0, str(SCRIPTS))
import e300_case as case

DECK = Path(__file__).parent / "fixtures" / "synthetic.e300"
FEED = {"temperature": "80 C", "pressure": "50 bara"}
XML = b'<simulation temperature="353.15 K" pressure="50 bara" flowRate="10000 kg/hr" separator="HP"/>'


class PortableCase(unittest.TestCase):
    def test_move_and_cleanup(self):
        data = DECK.read_bytes().replace(b"\n", b"\r\n")
        record = case.pack(case.parse(XML), data)
        paths = []

        def capture(tool, args):
            self.assertEqual(tool, "runProcess")
            model = args["processJson"]
            path = Path(model["fluid"]["e300FilePath"])
            paths.append(path)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(model["process"][1]["name"], "HP")
            self.assertEqual(
                model["process"][0]["properties"]["flowRate"], [10000, "kg/hr"]
            )
            return "ok"

        self.assertEqual(case.replay(json.loads(json.dumps(record)), capture), "ok")
        self.assertFalse(paths[0].exists())

    def test_compact_equivalence(self):
        spec = case.parse(b'<simulation temperature="80 C" pressure="50 bara"/>')
        self.assertEqual(spec, case.parse(json.dumps(FEED).encode()))
        model = case.definition(spec, "test")
        self.assertEqual(model["fluid"]["temperature"], 353.15)
        self.assertEqual(len(model["process"]), 1)

    def test_reject_loss_and_external_references(self):
        for extra in (
            {"path": "/tmp/x"},
            {"pressure": "50 barg"},
            {"pressure": "nan bara"},
            {"temperature": "-274 C"},
            {"flowRate": "1 kg/h"},
        ):
            with self.assertRaises(ValueError):
                case.pack(dict(FEED, **extra), DECK.read_bytes())
        for spec in (
            b'{"x":1,"x":2}',
            b"<!DOCTYPE x><simulation/>",
            b"<simulation><x/></simulation>",
        ):
            with self.assertRaises(ValueError):
                case.parse(spec)
        with self.assertRaises(ValueError):
            case.pack(FEED, b"INCLUDE\nsecret /")
        record = case.pack(FEED, DECK.read_bytes())
        for extra in ({"release": "old"}, {"e300": "modified"}, {"path": "/tmp/file"}):
            with self.assertRaises(ValueError):
                case.replay(dict(record, **extra), self.fail)

    @unittest.skipUnless(
        os.environ.get("NEQSIM_CASE_SCRIPTS"), "requires the Java MCP release"
    )
    def test_fresh_process_without_source(self):
        script = Path(os.environ["NEQSIM_CASE_SCRIPTS"]).resolve() / "e300_case.py"
        for spec in (json.dumps(FEED).encode(), XML):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "input").write_bytes(spec)
                (root / "deck").write_bytes(DECK.read_bytes())
                command = [sys.executable, "-PS", script]
                subprocess.check_call(
                    command + ["save", "input", "deck", "saved"], cwd=root
                )
                (root / "input").unlink()
                (root / "deck").unlink()
                raw = subprocess.check_output(command + ["run", "saved"], cwd=root)
                result = json.loads(json.loads(raw)["content"][0]["text"])
                self.assertEqual(result["status"], "success")
                self.assertTrue(result["provenance"]["converged"])
                report = result["report"]
                self.assertEqual("HP" in report, spec == XML)
                self.assertEqual(report["massBalanceEvidence"]["failedUnitCount"], 0)
                feed = report["feed"]
                # Direct 3.31.0 runProcess reference at 353.15 K and 50 bara (#5532).
                density = feed["properties"]["overall"]["density"]
                self.assertEqual(density["unit"], "kg/m3")
                self.assertAlmostEqual(
                    float(density["value"]), 669.3222482651192, places=6
                )
                for key, z in {
                    "methane": 0.01,
                    "propane": 0.04,
                    "PS1": 0.55,
                    "PS2": 0.4,
                }.items():
                    self.assertAlmostEqual(
                        float(feed["composition"]["overall"][key]["value"]),
                        z,
                        places=12,
                    )


if __name__ == "__main__":
    unittest.main()
