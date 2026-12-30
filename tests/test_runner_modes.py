"""Offline checks for the two moving MCP channels."""
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/neqsim/skills/neqsim/scripts"))
import runner_modes as modes
import refrigeration_example as refrigeration
sys.path.pop(0)


class RunnerModes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cache = Path(temp.name)
        env = patch.dict(os.environ, NEQSIM_MCP_VERSION="", NEQSIM_MCP_JAR="", NEQSIM_OFFLINE="")
        env.start()
        self.addCleanup(env.stop)
        self.release = dict(
            draft=False, prerelease=False, tag_name="v4.1.0",
            assets=[dict(name="neqsim-mcp-server-4.1.0-runner.jar",
                         digest="sha256:" + hashlib.sha256(b"test").hexdigest())],
        )

    def test_stable_checks_digest_before_install_and_rechecks_cache(self):
        with patch.object(modes, "metadata", return_value=self.release), patch.object(
            modes, "urlopen", side_effect=[io.BytesIO(b"test"), io.BytesIO(b"wrong")]
        ) as download:
            jar, info = modes.resolve("stable", self.cache)
            self.assertEqual(info["tag"], "v4.1.0")
            self.assertEqual(modes.resolve("stable", self.cache)[0], jar)
            download.assert_called_once()
            jar.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                modes.resolve("stable", self.cache)
            self.assertEqual(jar.read_bytes(), b"damaged")

    def test_reject_unpublished_or_ambiguous_release(self):
        for change in [dict(draft=True), dict(prerelease=True), dict(assets=[]),
                       dict(assets=self.release["assets"] * 2), dict(tag_name="v4.0.0-beta")]:
            with patch.object(modes, "metadata", return_value={**self.release, **change}):
                with self.assertRaises(ValueError):
                    modes.resolve("stable", self.cache)

    def test_master_changes_and_corrupted_build(self):
        def build(root, commit):
            jar = root / "test.jar"
            jar.write_text(commit)
            return jar

        with patch.object(modes, "metadata") as api, patch.object(
            modes, "build_master", side_effect=build
        ) as builder:
            api.return_value = {"sha": "a" * 40}
            original, info = modes.resolve("development", self.cache)
            self.assertEqual(info["commit"], "a" * 40)
            self.assertEqual(modes.resolve("development", self.cache)[0], original)
            builder.assert_called_once()
            api.return_value = {"sha": "b" * 40}
            new, info = modes.resolve("development", self.cache)
            self.assertNotEqual(new, original)
            self.assertEqual(builder.call_count, 2)
            new.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                modes.resolve("development", self.cache)

    def test_no_other_runner_on_failure(self):
        with patch.object(modes, "metadata", return_value={"sha": "a" * 40}), patch.object(
            modes, "build_master", side_effect=RuntimeError("failed")
        ):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                modes.resolve("development", self.cache)
            self.assertEqual(list(self.cache.iterdir()), [])

    def test_refused_api_reads_master_with_git(self):
        refused = OSError("HTTP Error 403: Forbidden")
        with patch.object(modes, "metadata", side_effect=refused), patch.object(
            modes.subprocess, "check_output", return_value="c" * 40 + "\trefs/heads/master\n"
        ) as git:
            self.assertEqual(modes.master_commit(), "c" * 40)
            self.assertEqual(git.call_args.args[0][:2], ["git", "ls-remote"])
            with self.assertRaisesRegex(OSError, "403"):
                modes.resolve("stable", self.cache)
        with patch.object(modes, "metadata", side_effect=refused), patch.object(
            modes.subprocess, "check_output", return_value=""
        ), self.assertRaisesRegex(ValueError, "Invalid NeqSim master commit"):
            modes.resolve("development", self.cache)

    def test_installed_maven_only_when_the_wrapper_cannot_start(self):
        wrapper = str(self.cache / ("mvnw.cmd" if os.name == "nt" else "mvnw"))
        for code, installed, expected in [(0, "mvn", wrapper), (1, "mvn", "mvn"), (1, None, wrapper)]:
            with patch.object(modes.subprocess, "run") as probe, patch.object(
                modes.shutil, "which", return_value=installed
            ):
                probe.return_value.returncode = code
                self.assertEqual(modes.maven_command(self.cache), expected)
                probe.assert_called_once()
                self.assertEqual(probe.call_args.args[0], [wrapper, "-v"])

    def test_no_silent_override_or_stale_offline_selection(self):
        with patch.object(modes, "metadata") as request:
            for key in ("NEQSIM_MCP_JAR", "NEQSIM_OFFLINE", "NEQSIM_MCP_VERSION"):
                with patch.dict(os.environ, {key: "1"}):
                    for mode in modes.MODES:
                        with self.assertRaises(ValueError):
                            modes.resolve(mode, self.cache)
            request.assert_not_called()


class RefrigerationExample(unittest.TestCase):
    def setUp(self):
        self.definition = json.loads(refrigeration.EXAMPLE.read_text(encoding="utf-8"))
        self.session = MagicMock()
        self.session.tools.return_value = {"getSchema": {}, "validateInput": {}, "runProcess": {}}
        self.schema = {"x-refrigerationSystem": {"type": "RefrigerationSystem"}}
        self.validation = {"status": "success", "valid": True}
        circuit = {"designBasis": {}, "results": {}, "compressorStages": [], "condenserOutlet": {}}
        self.result = {
            "status": "success", "qualityGate": {"verdict": "passed"},
            "report": {"cold": circuit, "warm": circuit}, "processDefinition": self.definition,
        }

    @staticmethod
    def reply(payload):
        return {"content": [{"type": "text", "text": json.dumps(payload)}]}

    def tool_calls(self):
        return [call.args[1]["name"] for call in self.session.request.call_args_list]

    def test_shipped_case_contains_live_coupling(self):
        cold, warm = self.definition["process"]
        self.assertEqual(cold["properties"]["refrigerant"], "ethane")
        self.assertEqual(cold["properties"]["levels"][0]["loads"][0]["duty_kW"], 1000.0)
        self.assertEqual(warm["properties"]["refrigerant"], "propane")
        self.assertEqual(warm["properties"]["levels"][0]["loads"],
                         [{"cascadeCondenserOf": cold["name"]}])
        self.assertNotIn("fluid", self.definition)

    def test_native_example_discovers_validates_then_runs_identical_definition(self):
        self.session.request.side_effect = [
            self.reply(self.schema), self.reply(self.validation), self.reply(self.result)
        ]
        self.assertEqual(refrigeration.run_example(self.session, self.definition), self.result)
        self.assertEqual(self.tool_calls(), ["getSchema", "validateInput", "runProcess"])
        validation, run = self.session.request.call_args_list[1:]
        self.assertEqual(
            validation.args[1]["arguments"]["inputJson"], run.args[1]["arguments"]["processJson"]
        )

    def test_unavailable_native_schema_never_dispatches_a_calculation(self):
        self.session.request.return_value = self.reply({"type": "object"})
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            refrigeration.run_example(self.session, self.definition)
        self.assertEqual(self.tool_calls(), ["getSchema"])

    def test_preflight_rejection_never_dispatches_a_calculation(self):
        self.session.request.side_effect = [self.reply(self.schema), self.reply({"valid": False})]
        with self.assertRaisesRegex(RuntimeError, "preflight rejected"):
            refrigeration.run_example(self.session, self.definition)
        self.assertEqual(self.tool_calls(), ["getSchema", "validateInput"])

    def test_failed_or_incomplete_result_is_not_reported_as_success(self):
        for result in [
            {**self.result, "qualityGate": {"verdict": "failed"}},
            {**self.result, "report": {"cold": {}}},
            {**self.result, "processDefinition": None},
        ]:
            self.session.request.side_effect = [
                self.reply(self.schema), self.reply(self.validation), self.reply(result)
            ]
            with self.assertRaises(RuntimeError):
                refrigeration.run_example(self.session, self.definition)

    def test_contradictory_schema_copies_are_rejected(self):
        self.session.request.return_value = {
            **self.reply(self.schema), "structuredContent": {"type": "object"}
        }
        with self.assertRaisesRegex(RuntimeError, "ambiguous"):
            refrigeration.run_example(self.session, self.definition)
        self.assertEqual(self.tool_calls(), ["getSchema"])


if __name__ == "__main__":
    unittest.main()
