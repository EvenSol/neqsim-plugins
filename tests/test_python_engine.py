"""Offline checks for direct Python on the selected runner. No Java is started."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/neqsim/skills/neqsim/scripts"))
import python_engine as engine
sys.path.pop(0)

IDENTITY = {"mode": "development", "commit": "a" * 40, "sha256": "b" * 64}


class PythonEngine(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.jar = Path(temp.name) / "runner.jar"
        self.jar.touch()
        self.other = Path(temp.name) / "wheel.jar"
        self.other.touch()
        self.jpype = MagicMock()
        self.jpype.isJVMStarted.return_value = False
        self.load(self.jar)
        for item in (
            patch.dict(sys.modules, jpype=self.jpype),
            patch.dict(os.environ, NEQSIM_REQUIRE_MCP="", NEQSIM_JVM_ARGS="", NEQSIM_JVM_MAX_HEAP=""),
            patch.object(engine, "_ACTIVE", None),
        ):
            item.start()
            self.addCleanup(item.stop)
        self.resolve = patch.object(
            engine.runner_modes, "resolve", return_value=(self.jar, dict(IDENTITY))
        )
        self.resolved = self.resolve.start()
        self.addCleanup(self.resolve.stop)

    def load(self, jar):
        self.jpype.JClass.return_value = SimpleNamespace(get=lambda uri: jar)

    def test_starts_only_the_selected_jar_and_reports_it(self):
        _, identity = engine.start("development")
        self.assertEqual(identity, IDENTITY)
        self.assertEqual(self.jpype.startJVM.call_args.kwargs["classpath"], [str(self.jar)])
        self.jpype.isJVMStarted.return_value = True
        self.assertEqual(engine.start("development")[1], IDENTITY)
        self.jpype.startJVM.assert_called_once()
        with self.assertRaisesRegex(RuntimeError, "fresh process"):
            engine.start("stable")

    def test_refuses_a_running_wheel(self):
        self.jpype.isJVMStarted.return_value = True
        with self.assertRaisesRegex(RuntimeError, "fresh process"):
            engine.start("development")
        self.resolved.assert_not_called()

    def test_refuses_classes_from_another_jar(self):
        self.load(self.other)
        with self.assertRaisesRegex(RuntimeError, "not the selected runner"):
            engine.start("development")

    def test_failed_selection_does_not_fall_back(self):
        self.resolved.side_effect = RuntimeError("build failed")
        with self.assertRaisesRegex(RuntimeError, "build failed"):
            engine.start("development")
        self.jpype.startJVM.assert_not_called()

    def test_required_mcp_rules_out_python(self):
        with patch.dict(os.environ, NEQSIM_REQUIRE_MCP="1"):
            with self.assertRaisesRegex(RuntimeError, "REQUIRE_MCP"):
                engine.start("development")
        self.resolved.assert_not_called()


if __name__ == "__main__":
    unittest.main()
