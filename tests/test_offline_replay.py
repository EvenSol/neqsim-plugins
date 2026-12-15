"""Capture without a cached runner, then require real MCP on both receivers."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class OfflineReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.root = Path(folder.name)
        with ZipFile(ROOT / "dist/neqsim-gas-water-study.zip") as kit:
            kit.extractall(cls.root)
        with ZipFile(cls.root / "dist/neqsim.zip") as session:
            session.extractall(cls.root / "session")
        cls.scripts = cls.root / "session/skills/neqsim/scripts"
        cls.script = cls.scripts / "replay_water.py"
        sys.path.insert(0, str(cls.scripts))
        cls.addClassCleanup(sys.path.remove, str(cls.scripts))
        cls.trial = subprocess.check_output(
            [sys.executable, "-I", "-S", cls.script, "--new-trial"], text=True
        ).strip()
        cls.offline = {
            **os.environ,
            "NEQSIM_OFFLINE": "1",
            "NEQSIM_MCP_CACHE": str(cls.root / "empty"),
            "NEQSIM_MCP_JAR": "",
            "NEQSIM_REQUIRE_MCP": "0",
        }
        cls.capture = [
            sys.executable,
            cls.script,
            "--allow-offline-jpype",
            "--trial",
            cls.trial,
            "--capture",
        ]

    def reject(self, args, message, **changes):
        proc = subprocess.run(
            args, env={**self.offline, **changes}, capture_output=True, text=True
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(proc.stdout)
        self.assertIn(message, proc.stderr)

    def test_capture_boundaries(self):
        path = self.root / "blocked.json"
        self.reject(
            [sys.executable, self.script, "--capture", path], "Offline mode requires"
        )
        self.reject(
            [sys.executable, self.script, "--capture", path, "--allow-offline-jpype"],
            "requires --capture and --trial",
        )
        self.reject(
            [*self.capture, path], "Offline mode requires", NEQSIM_REQUIRE_MCP="1"
        )
        self.reject(
            [*self.capture, path],
            "Qualification failed",
            NEQSIM_MCP_JAR=str(self.root / "missing.jar"),
        )
        corrupt = self.root / "corrupt"
        corrupt.mkdir()
        from mcp_session import JAR_NAME

        (corrupt / JAR_NAME).write_bytes(b"wrong")
        self.reject(
            [*self.capture, path], "checksum mismatch", NEQSIM_MCP_CACHE=str(corrupt)
        )
        self.assertFalse(path.exists())

    def test_lab_keeps_fallback_explicit(self):
        folder = self.root / "offline-lab"
        lab = [
            sys.executable,
            self.scripts / "water_lab.py",
            folder,
            "--trial",
            self.trial,
        ]
        self.reject(lab, "Offline mode requires")
        lab.append("--allow-offline-jpype")
        self.reject(lab, "Offline mode requires", NEQSIM_REQUIRE_MCP="1")
        self.assertFalse(folder.exists())
        receipt = json.loads(subprocess.check_output(lab, env=self.offline))
        self.assertEqual(receipt["route"], "local-jpype")
        self.assertEqual(receipt["trial"], self.trial)
        self.assertIsNone(receipt["tools"])
        raw = (folder / "case.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), receipt["artifact_sha256"])
        self.assertNotIn("quality_gate", json.loads(raw)["results"][0])
        key = (folder / "solution.md").read_text(encoding="utf-8")
        self.assertIn("local-jpype", key)
        self.assertIn("0.01030%", key)
        self.reject(lab, "offline-lab")
        self.assertEqual(raw, (folder / "case.json").read_bytes())

    def test_lab_withholds_incomplete_or_warned_solution(self):
        from water_lab import capture_lab

        folder = self.root / "unissued"
        with patch("replay_water.run") as capture:
            for field in ("warnings", "applicability_warnings"):
                capture.return_value = (
                    {},
                    [{"temperature_K": 293.15, field: ["review"]}],
                )
                with self.assertRaisesRegex(ValueError, "Review flash warnings"):
                    capture_lab(folder)
                self.assertFalse(folder.exists())
            capture.return_value = ({}, [])
            with self.assertRaises(ValueError):
                capture_lab(folder)
            self.assertFalse(folder.exists())

    def test_no_retry_after_startup(self):
        import replay_water as replay

        with patch.object(replay, "resolve_jar"), patch.object(
            replay, "verified", return_value=True
        ), patch.object(replay.mcp_stdio, "start") as start, patch.object(
            replay, "direct_results"
        ) as direct:
            session = start.return_value.__enter__.return_value
            session.tools.return_value = {"runFlash": {}}
            session.request.side_effect = TimeoutError("after invocation")
            path = self.root / "timeout.json"
            with self.assertRaisesRegex(
                RuntimeError, "Do not retry automatically"
            ) as raised:
                replay.run(path, None, trial=self.trial, allow_offline_jpype=True)
            self.assertIsInstance(raised.exception.__cause__, TimeoutError)
            session.request.assert_called_once()
            direct.assert_not_called()
            self.assertFalse(path.exists())

    def test_runner_still_preferred(self):
        path = self.root / "stdio.json"
        receipt = json.loads(subprocess.check_output([*self.capture, path]))
        self.assertEqual(receipt["source_route"], "local-stdio")
        self.assertGreater(receipt["tools"], 0)
        self.assertNotIn("loaded_runtime_sha256", json.loads(path.read_bytes())["case"])
        self.reject(
            [
                sys.executable,
                "-I",
                "-S",
                self.script,
                "--verify",
                path,
                "--from-jpype",
                "--trial",
                self.trial,
                "--sha256",
                receipt["artifact_sha256"],
            ],
            "Incompatible public case",
        )

    def test_transfer(self):
        path = self.root / "direct.json"
        receipt = json.loads(
            subprocess.check_output([*self.capture, path], env=self.offline)
        )
        self.assertEqual(receipt["route"], "local-jpype")
        self.assertIsNone(receipt["tools"])
        record = json.loads(path.read_bytes())
        self.assertNotIn("runner_sha256", record["case"])
        self.assertNotIn("quality_gate", record["results"][0])
        args = [
            "--from-jpype",
            "--trial",
            self.trial,
            "--sha256",
            receipt["artifact_sha256"],
        ]
        for route, command in (
            ("local-stdio", [self.script, "--verify", path]),
            ("full-pack-stdio", [self.root / "tests/full_pack_replay.py", path]),
        ):
            check = [sys.executable, "-I", "-S", *command]
            self.reject([*check, *args[1:]], "Incompatible public case")
            self.reject([*check, *args[:3]], "requires --sha256")
            self.reject([*check, *args[:1], *args[3:]], "requires --trial")
            self.reject([*check, *args], "Offline mode requires")
            verified = json.loads(subprocess.check_output([*check, *args]))
            self.assertEqual(verified["route"], route)
            self.assertEqual(verified["source_route"], "local-jpype")
            self.assertTrue(verified["trial_checked"] and verified["transfer_checked"])
            self.assertEqual(verified["artifact_sha256"], receipt["artifact_sha256"])
            for actual, expected in zip(
                verified["wet_gas_water_ppm_mol"],
                receipt["wet_gas_water_ppm_mol"],
                strict=True,
            ):
                self.assertAlmostEqual(actual, expected, delta=0.01)

        for key, value, message in (
            ("case", {"loaded_runtime_sha256": "0" * 64}, "Incompatible public case"),
            ("results", {"quality_gate": "passed"}, "Field mismatch"),
            ("results", {"temperature_K": 300}, "Incorrect direct replay temperature"),
        ):
            altered = json.loads(json.dumps(record))
            target = altered["case"] if key == "case" else altered["results"][0]
            target.update(value)
            raw = json.dumps(altered).encode()
            path.write_bytes(raw)
            self.reject(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    self.script,
                    "--verify",
                    path,
                    *args[:-1],
                    hashlib.sha256(raw).hexdigest(),
                ],
                message,
            )

        # Preserve component closure but assign each phase the wrong identity.
        # A matching digest and exact balances cannot replace a real rerun.
        gas, water = record["results"][0]["phases"]
        gas["phase"], water["phase"] = water["phase"], gas["phase"]
        raw = json.dumps(record).encode()
        path.write_bytes(raw)
        failed = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                self.script,
                "--verify",
                path,
                *args[:-1],
                hashlib.sha256(raw).hexdigest(),
            ],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse(failed.stdout)
        self.assertIn("Numerical mismatch", failed.stderr)


if __name__ == "__main__":
    unittest.main()
