"""Separate gas-water transport regressions from experimental acceptance."""

import hashlib
import json
import os
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))
sys.path.insert(0, str(ROOT / "plugins/neqsim/skills/neqsim/scripts"))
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

    def test_version_mismatch_is_not_a_missing_wheel(self):
        with patch.object(gas_water, "version", return_value="unexpected"):
            with self.assertRaisesRegex(ValueError, "wheel differs"):
                gas_water.reference_route("4.0.0-alpha.1")

    def test_older_pinned_wheel_uses_the_server_jar(self):
        with patch.object(gas_water, "version", return_value="3.32.0"):
            self.assertEqual(gas_water.reference_route("3.32.0"), "wheel-jpype")
            self.assertEqual(gas_water.reference_route("4.0.0-alpha.1"), "runner-java")

    def test_java_batch_rejects_missing_duplicate_or_wrong_state(self):
        gas = "STATE 283.0 43.74 gas 0.9 0.999 0.001 1 1".replace(" ", "\t")
        liquid = gas.replace("gas", "aqueous")
        for bad in ([gas], [gas, liquid, gas], [gas, liquid.replace("43.74", "40")]):
            with self.assertRaises(ValueError):
                gas_water.parse_states(bad, [(283.0, 43.74)])

    def test_direct_checks_are_not_just_phase_counts(self):
        row = {
            "phases": [
                {
                    "phase": name,
                    "mole_fraction": 0.5,
                    "composition": {"methane": 0.9, "water": 0.1},
                }
                for name in ("gas", "aqueous")
            ]
        }
        same = (0.5, 0.9, 0.1, 1, 1)
        for bad in (
            (0.51, 0.9, 0.1, 1, 1),
            (0.5, 0.9, 0.1, 1, math.nan),
            (0.5, 0.9, 0.1, 1, 2),
        ):
            with self.assertRaises(ValueError):
                gas_water.direct_check(row, {"gas": same, "aqueous": bad})

    def test_observation_bounds(self):
        valid = {
            "mcp_elapsed_s": 2.5,
            "runner_peak_rss_bytes": None,
            "max_phase_difference": 1e-8,
            "max_abs_component_residual": 1e-8,
            "max_relative_fugacity_gap": 1e-5,
        }
        gas_water.check_observations(valid)
        for field, bad_values in (
            ("mcp_elapsed_s", [-1, 0, True, math.inf]),
            ("runner_peak_rss_bytes", [False, 0, -1, 0.5]),
            ("max_phase_difference", [None, -1e-12, 1.01e-8]),
            ("max_abs_component_residual", [-1e-10, True, math.nan]),
            ("max_relative_fugacity_gap", [1.0001e-5, -1e-9]),
        ):
            for value in bad_values:
                with self.subTest(field=field, value=value), self.assertRaises(
                    ValueError
                ):
                    gas_water.check_observations({**valid, field: value})

    def extract_study(self, directory):
        # No local cache, study output, enterprise overlay or extra file may ship.
        with ZipFile(ROOT / "dist/neqsim-gas-water-study.zip") as kit:
            self.assertCountEqual(
                kit.namelist(),
                [
                    "README.md",
                    "LICENSE",
                    "benchmarks/gas_water.py",
                    "benchmarks/pvt_hold.py",
                    "tests/FlashReference.java",
                    "tests/full_pack_replay.py",
                    "dist/neqsim.zip",
                    "dist/neqsim-public-packs.zip",
                ],
            )
            for name in kit.namelist():
                path = "benchmarks/gas-water-study.md" if name == "README.md" else name
                self.assertEqual(kit.read(name), (ROOT / path).read_bytes())
            kit.extractall(directory)

    def test_study_without_local_runner(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.extract_study(root)
            env = {
                **os.environ,
                "NEQSIM_OFFLINE": "1",
                "NEQSIM_MCP_CACHE": str(root / "empty"),
            }
            env.pop("NEQSIM_MCP_JAR", None)
            process = subprocess.run(
                [sys.executable, "-I", "-S", "benchmarks/gas_water.py", "result.json"],
                env=env,
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertEqual(process.returncode, 1)
            self.assertIn("Offline mode requires", process.stderr)
            self.assertFalse((root / "result.json").exists())
            self.assertNotIn("artifact_sha256=", process.stderr)

    def test_extracted_packages(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "report.json"
            command = [
                sys.executable,
                gas_water.__file__,
                str(output),
                "--require-targets",
            ]
            run = subprocess.run(command, stderr=subprocess.PIPE, text=True)
            sys.stderr.write(run.stderr)
            self.assertIn(run.returncode, (0, 2))
            report = json.loads(output.read_text())
            self.assertEqual(run.returncode == 0, report["meets_both_targets"])
            self.assertEqual(report["reference_route"], "runner-java")
            digest = hashlib.sha256(output.read_bytes()).hexdigest()
            self.assertIn(f"artifact_sha256={digest}", run.stderr)
            # The recipient has only the downloaded study ZIP and report.
            recipient = Path(folder) / "clean executor"
            self.extract_study(recipient)
            copy = Path(folder) / "retrieved copy.json"
            copy.write_bytes(output.read_bytes())
            replay = [
                sys.executable,
                "-I",
                "-S",
                str(recipient / "benchmarks/gas_water.py"),
                "--require-targets",
                "--verify",
                str(copy),
                "--sha256",
            ]
            other = subprocess.run(
                [*replay, digest], cwd=recipient, capture_output=True, text=True
            )
            self.assertEqual(other.returncode, run.returncode, other.stderr)
            self.assertIn("Verified transfer and numerical replay", other.stderr)
            self.assertEqual(json.loads(other.stdout)["reference_route"], "runner-java")
            # A changed answer cannot be certified even with a recomputed checksum.
            copy.write_text(
                json.dumps(
                    {**report, "meets_both_targets": not report["meets_both_targets"]}
                )
            )
            changed = hashlib.sha256(copy.read_bytes()).hexdigest()
            for sha, message in (
                (digest, "SHA-256 mismatch"),
                (changed, "meets_both_targets"),
            ):
                failed = subprocess.run([*replay, sha], capture_output=True, text=True)
                self.assertEqual(failed.returncode, 1, failed.stderr)
                self.assertIn(message, failed.stderr)
                self.assertNotIn("Verified transfer", failed.stderr)
            copy.write_text(json.dumps({**report, "mcp_elapsed_s": -100}))
            invalid = subprocess.run(
                [*replay, hashlib.sha256(copy.read_bytes()).hexdigest()],
                env={**os.environ, "NEQSIM_MCP_JAR": str(copy)},
                capture_output=True,
                text=True,
            )
            self.assertEqual(invalid.returncode, 1)
            self.assertIn("Invalid MCP elapsed time", invalid.stderr)
            self.assertNotIn("Verified transfer", invalid.stderr)
            copy.write_text(json.dumps({**report, "engine": "stale"}))
            stale = subprocess.run(
                [*replay, hashlib.sha256(copy.read_bytes()).hexdigest()],
                env={**os.environ, "NEQSIM_MCP_JAR": str(copy)},
                capture_output=True,
                text=True,
            )
            self.assertEqual(stale.returncode, 1)
            self.assertIn("Incompatible report field: engine", stale.stderr)
            self.assertEqual(report["n_points"], 22)
            self.assertEqual(report["n_skipped"], 0)
            self.assertEqual(report["converged_flashes"], 26)
            self.assertEqual(report["warning_count"], 0)
            self.assertIsNone(report["fraction_within_uncertainty"])
            # Guard against degradation from the 3.31.0 baseline, unchanged on 3.32.0.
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
