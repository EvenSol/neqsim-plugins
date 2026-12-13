"""Qualify the merged reservoir adapter against the shipped public pack and wheel."""

import contextlib
from importlib.metadata import version
import io
import math
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class ReservoirPackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        prefix = "neqsim-community/skills/neqsim-reservoir-surface-coupling/"
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as bundle:
            for name in bundle.namelist():
                if name.startswith(prefix):
                    bundle.extract(name, folder.name)
        cls.package = Path(folder.name) / prefix
        src = str(cls.package / "src")
        sys.path.insert(0, src)
        cls.addClassCleanup(sys.path.remove, src)

    def test_summary_handoff(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            from reservoir_surface_coupling.summary import forecast_request

            self.assertTrue(
                Path(sys.modules[forecast_request.__module__].__file__).is_relative_to(
                    self.package
                )
            )
            source = root / "annual.csv"
            header = "year,FOPR_Sm3_d,FWPR_Sm3_d,FGPR_Sm3_d,FPR_bara\n"
            source.write_text(header + "2030,75,25,900,210\n")
            payload = forecast_request(source, "public", {"years": []})
            self.assertEqual(payload["request"]["years"][0]["waterCut"], 0.25)
            source.write_text(header + "2030,0,10,200,210\n")
            with self.assertRaisesRegex(ValueError, "non-oil"):
                forecast_request(source, "public", {"years": []})

    def test_tieback_rebuild_after_invalid_scenario(self):
        # This is the skill's local Java API example. No OPM executable or
        # forecast action is implied by successful JPype execution.
        self.assertEqual(version("neqsim"), "3.31.0")
        with contextlib.redirect_stdout(io.StringIO()):
            demo = runpy.run_path(str(self.package / "examples/tieback.py"))
        self.assertTrue(
            Path(
                sys.modules["reservoir_surface_coupling.tieback"].__file__
            ).is_relative_to(self.package)
        )
        records = [demo["base"]] + [row["output"] for row in demo["rows"]]
        self.assertEqual(len(records), 9)
        for case in records:
            self.assertTrue(case["converged"])
            # Use the public example's absolute closure criterion for its sweep.
            self.assertLess(abs(case["mass_residual_kg_hr"]), 1e-4)
            self.assertGreater(case["discharge_C"], case["basis"]["discharge_limit_C"])
            self.assertTrue(case["hot_discharge"])
            self.assertIsNone(case["npsh_margin_m"])
            self.assertTrue(case["suction_review"])
        first, failed, retry = list(
            demo["sweep"](
                demo["j"], demo["factory"], demo["spec"], [0.8, 0.0, 0.8], [0.2], [2.0]
            )
        )
        self.assertEqual(failed["status"], "failed")
        self.assertIn("rate multiplier", failed["error"])
        self.assertNotIn("output", failed)
        # Same inputs, same JVM. Bound numerical drift after rebuilding.
        for key in ("arrival_bara", "arrival_C", "compressor_kW", "pump_kW"):
            self.assertTrue(
                math.isclose(first["output"][key], retry["output"][key], rel_tol=1e-8),
                key,
            )


if __name__ == "__main__":
    unittest.main()
