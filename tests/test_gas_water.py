"""Separate gas-water transport regressions from experimental acceptance."""

import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))
import gas_water


class GasWaterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as bundle:
            bundle.extractall(temp.name)
        src = (
            Path(temp.name)
            / "neqsim-community/skills/neqsim-thermoml-experimental-data/src"
        )
        sys.path.insert(0, str(src))
        cls.addClassCleanup(sys.path.remove, str(src))
        cls.points = gas_water.measured_points()

    def test_table_units_and_binary_selection(self):
        self.assertEqual(len(self.points), 22)
        self.assertEqual(len(set(map(gas_water.key, self.points))), 22)
        point = self.points[10]
        self.assertEqual(gas_water.key(point), (283.0, 43.74))
        self.assertAlmostEqual(point.value * 1e6, 313)
        self.assertIsNone(point.uncertainty)
        self.assertEqual(gas_water.key(self.points[-1]), (297.6, 38.65))

    def test_mean_cannot_hide_outlier_or_invalid_prediction(self):
        results = {gas_water.key(p): p.value for p in self.points}
        self.assertTrue(
            gas_water.score_points(self.points, results)["meets_both_targets"]
        )
        state = (283.0, 43.74)
        results[state] *= 1.10
        score = gas_water.score_points(self.points, results)
        self.assertEqual(score["mean_only_status"], "PASS")
        self.assertFalse(score["meets_both_targets"])
        for bad in [math.nan, math.inf, -0.1, 313]:
            results[state] = bad
            with self.assertRaisesRegex(ValueError, "mole fraction"):
                gas_water.score_points(self.points, results)
        del results[state]
        with self.assertRaisesRegex(ValueError, "one prediction"):
            gas_water.score_points(self.points, results)

    def test_extracted_packages(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "report.json"
            command = [
                sys.executable,
                gas_water.__file__,
                str(output),
                "--require-targets",
            ]
            run = subprocess.run(command)
            self.assertIn(run.returncode, (0, 2))
            report = json.loads(output.read_text())
            self.assertEqual(run.returncode == 0, report["meets_both_targets"])
            self.assertEqual(report["n_points"], 22)
            self.assertEqual(report["n_skipped"], 0)
            self.assertEqual(report["converged_flashes"], 26)
            self.assertEqual(report["warning_count"], 0)
            self.assertIsNone(report["fraction_within_uncertainty"])
            # Guard against degradation from the pinned 3.31.0 baseline.
            # A model improvement can pass without preserving an old outlier.
            self.assertLessEqual(report["aad_pct"], 2.750)
            self.assertLessEqual(report["max_abs_pct"], 9.115)
            corners = report["instrument_sensitivity"]
            self.assertEqual(len(corners), 4)
            self.assertTrue(all(0 < r["wet_water_ppm_mol"] < 1e6 for r in corners))
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)
            self.assertEqual(json.loads(output.read_text()), report)


if __name__ == "__main__":
    unittest.main()
