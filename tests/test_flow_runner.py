"""Exercise the launcher contract without requiring an installed simulator."""

import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins/neqsim/skills/neqsim/scripts/run_flow.py"
)
spec = importlib.util.spec_from_file_location("run_flow", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


class FlowRunnerTest(unittest.TestCase):
    def test_exit_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case = root / "field case.DATA"
            case.write_text("RUNSPEC")
            for code in (0, 1):
                folder = root / str(code)
                version = subprocess.CompletedProcess([], 0, "Flow test", "")
                with patch.object(
                    subprocess,
                    "run",
                    side_effect=[version, subprocess.CompletedProcess([], code)],
                ) as launch:
                    result = runner.run(SCRIPT, case, folder, 30)
                    self.assertEqual(
                        launch.call_args.kwargs["cwd"], case.parent.resolve()
                    )
                    self.assertEqual(result["command"][1], str(case.resolve()))
                    self.assertEqual(result["returncode"], code)
                    self.assertEqual(result["status"] == "failed", code != 0)
                    self.assertEqual(
                        json.loads((folder / "manifest.json").read_text()), result
                    )
                with self.assertRaises(FileExistsError):
                    runner.run(SCRIPT, case, folder, 30)

    def test_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / "case.DATA"
            case.touch()
            output = Path(tmp) / "run"
            with patch.object(
                subprocess, "run", side_effect=subprocess.TimeoutExpired([], 15)
            ), self.assertRaises(subprocess.TimeoutExpired):
                runner.run(SCRIPT, case, output, 30)
            self.assertEqual(
                json.loads((output / "manifest.json").read_text())["status"], "timeout"
            )


if __name__ == "__main__":
    unittest.main()
