"""Offline checks of the fluid library: no Java, no network, no NeqSim run."""

import contextlib
import importlib.util
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL = Path(__file__).resolve().parents[1] / "plugins/neqsim/skills/neqsim"
spec = importlib.util.spec_from_file_location("fluid_library", SKILL / "scripts/fluid_library.py")
fl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fl)


class FluidLibrary(unittest.TestCase):
    def test_offline_checks_pass(self):
        problems, count = fl.check_offline()
        self.assertEqual(problems, [])
        self.assertGreaterEqual(count, 40)

    def test_dense_co2_uses_the_same_model_in_the_catalog_and_process_input(self):
        entry = fl.discover(("core",))["co2-rich-ccs-stream"]
        model = fl.read_json(fl.data_file(entry))["model"]
        self.assertEqual(model, "GERG2008")
        self.assertEqual(entry["meta"]["eos"], model)

    def test_reservoir_types_and_water(self):
        entries = {n: e["meta"] for n, e in fl.discover().items() if e["meta"]["kind"] == "reservoir"}
        self.assertEqual({m["reservoirType"] for m in entries.values()}, {"gas", "gas-condensate", "oil", "heavy-oil"})
        for name, meta in entries.items():
            self.assertEqual(fl.has_water(meta), "with-water" in name, name)
            self.assertEqual("uncharacterized" in name, meta["format"] == "lab-json", name)

    def test_shipped_fluids_are_public_and_synthetic(self):
        for name, e in fl.discover().items():
            self.assertEqual(e["meta"]["classification"], "public", name)
            self.assertEqual(e["meta"]["status"], "synthetic", name)

    def test_flash_skips_summary_numbers_alongside_phases(self):
        phase = {"density": {"value": 37.71}, "molar mass": {"value": 0.01804}}
        fluids = [name for name, entry in fl.discover().items() if entry["meta"]["format"] == "fluid-json"]
        self.assertIn("lean-natural-gas", fluids)
        for name in fluids:
            for extra in ({}, {"density_kgm3": 37.71}):
                with self.subTest(name=name, extra=extra):
                    properties = {"gas": phase, **extra, "overall": phase}
                    reply = {"status": "success", "data": {"flash": {"phases": ["gas"]},
                                                           "fluid": {"properties": properties}}}
                    output = io.StringIO()
                    with patch.object(fl, "run_flash", return_value=[reply]), contextlib.redirect_stdout(output):
                        fl.main(["flash", name, "--temperature", "40:C", "--pressure", "50:bara"])
                    self.assertEqual([line for line in output.getvalue().splitlines() if ": density" in line], [
                        "  gas: density 37.71 kg/m3, molar mass 18.04 g/mol",
                        "  overall: density 37.71 kg/m3, molar mass 18.04 g/mol",
                    ])
                    self.assertNotIn("3.32.0", output.getvalue())

    def test_add_is_confidential_and_percent_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["NEQSIM_FLUID_LIBRARY_USER"] = tmp
            try:
                good = Path(tmp) / "g.json"
                good.write_text('{"model":"SRK","components":{"methane":0.9,"ethane":0.1}}')
                fl.main(["add", str(good), "--name", "my-gas"])
                self.assertEqual(fl.discover(("user",))["my-gas"]["meta"]["classification"], "confidential")
                bad = Path(tmp) / "b.json"
                bad.write_text('{"components":{"methane":90,"ethane":10}}')
                with self.assertRaises(SystemExit):
                    fl.main(["add", str(bad), "--name", "bad-gas"])
                with self.assertRaises(SystemExit):
                    fl.main(["share", "my-gas"])
            finally:
                del os.environ["NEQSIM_FLUID_LIBRARY_USER"]


if __name__ == "__main__":
    unittest.main()
