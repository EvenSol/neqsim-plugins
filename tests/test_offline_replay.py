"""Qualify unexecuted requests and offline captures on both MCP receivers."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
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
            args,
            env={**self.offline, **changes},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertFalse(proc.stdout)
        self.assertIn(message, proc.stderr)
        return proc.stderr

    def test_install_check_reads_only_case_files(self):
        cli = [sys.executable, "-I", "-S", self.script, "--check-install"]
        skill = self.root / "detached"
        shutil.copytree(self.scripts.parent, skill)
        (skill / "local-study.json").write_text("unrelated")
        result = json.loads(subprocess.check_output([*cli, skill], env={**self.offline, "PATH": ""}))
        self.assertFalse(result["executed"])
        self.assertEqual(result["operation"], "case_files_matched")
        self.assertRegex(result["session_sha256"], r"^[0-9a-f]{64}$")
        # Same version and pins, but a stale routing script and missing index.
        (skill / "scripts/route.py").write_text("raise AssertionError('must never import')")
        (skill / "references/public-pack.json").unlink()
        err = self.reject([*cli, skill], "scripts/route.py")
        self.assertIn("references/public-pack.json", err)
        self.assertNotIn(str(skill), err)
        self.assertNotIn("local-study", err)
        self.assertNotIn("must never import", err)

    def test_session_bound_request_rejects_drift_before_java(self):
        skill = self.root / "other-skill"
        shutil.copytree(self.scripts.parent, skill)
        cli = [sys.executable, "-I", "-S"]
        request = self.root / "bound.json"
        output = self.root / "bound-result.json"
        trial = ["--trial", self.trial]
        self.reject([*cli, self.script, "--bind-session", "--capture", output, *trial],
                    "requires --prepare")
        prepare = [*cli, self.script, "--prepare", request, "--bind-session", *trial]
        ticket = json.loads(subprocess.check_output(prepare, env={**self.offline, "PATH": ""}))
        self.assertEqual(ticket["status"], "unexecuted")
        plan = json.loads(request.read_bytes())
        self.assertEqual(plan["schema"], "neqsim.wet-gas.request.v3")
        self.assertEqual(plan["session_sha256"], ticket["session_sha256"])
        self.assertNotIn("required_profile", plan)
        capture = [*cli, skill / "scripts/replay_water.py", "--capture", output, *trial,
                   "--request", request, "--request-sha256", ticket["request_sha256"]]
        self.reject(capture, "Offline mode requires")
        for name in ("SKILL.md", "references/public-pack.json", "scripts/catalog.py"):
            with self.subTest(file=name):
                path = skill / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                self.reject(capture, "session files")
                path.write_bytes(original)
        (skill / "references/public-pack.json").unlink()
        self.reject(capture, "references/public-pack.json")
        self.assertFalse(output.exists())

    def test_session_and_profile_bound_receivers(self):
        cli = [sys.executable, "-I", "-S"]
        request = self.root / "bound-profile.json"
        result = self.root / "bound-profile-result.json"
        trial = ["--trial", self.trial]
        env = {**os.environ, "NEQSIM_MCP_PROFILE": "ENTERPRISE"}
        ticket = json.loads(subprocess.check_output(
            [*cli, self.script, "--prepare", request, "--bind-session", *trial], env=env
        ))
        self.assertEqual(ticket["required_profile"], "ENTERPRISE")
        proof = ["--request", request, "--request-sha256", ticket["request_sha256"]]
        capture = [*cli, self.script, "--capture", result, *trial, *proof]
        self.reject(capture, "requires matching", NEQSIM_MCP_PROFILE="STUDY_TEAM")
        self.assertFalse(result.exists())
        issued = json.loads(subprocess.check_output(capture, env=env))
        self.assertEqual(issued["verified_profile"], "ENTERPRISE")
        self.check_attachment(result, "local-stdio", issued, proof)
        for receiver in ([self.script, "--verify"], [self.root / "tests/full_pack_replay.py"]):
            verify = [*cli, *receiver, result, *trial, "--sha256", issued["artifact_sha256"], *proof]
            verified = json.loads(subprocess.check_output(verify, env=env))
            self.assertEqual(verified["request_sha256"], ticket["request_sha256"])
            self.assertEqual(verified["verified_profile"], "ENTERPRISE")

        # Neither receiver may count an unchanged result against a different
        # local discovery script, even when all release metadata is identical.
        other = self.root / "stale"
        shutil.copytree(self.scripts.parent, other / "skills/neqsim")
        scripts = other / "skills/neqsim/scripts"
        (scripts / "route.py").write_text("# older route")
        for receiver in ([scripts / "replay_water.py", "--check"],
                         [self.root / "tests/full_pack_replay.py", "--check", other]):
            self.reject([*cli, *receiver, result, *trial, "--sha256", issued["artifact_sha256"],
                         *proof], "session files", PATH="")

    def test_prepare_only(self):
        import replay_water as replay

        request = self.root / "unexecuted.json"
        with (
            patch.object(replay, "resolve_jar") as resolve,
            patch.object(replay, "direct_results") as direct,
        ):
            receipt = replay.prepare(request, self.trial)
            resolve.assert_not_called()
            direct.assert_not_called()
        self.assertEqual(receipt["status"], "unexecuted")
        self.assertEqual(
            set(receipt), {"operation", "status", "trial", "request_sha256"}
        )
        plan = json.loads(request.read_bytes())
        self.assertEqual(set(plan), {"schema", "trial", "status", "planned_case"})
        self.assertEqual(plan["planned_case"], replay.contract())
        self.assertEqual(plan["status"], "unexecuted")
        cli = [sys.executable, "-I", "-S", self.script]
        self.reject([*cli, "--prepare", request], "requires --trial")
        self.reject([*cli, "--prepare", request, "--trial", self.trial], "File exists")
        for receiver in (
            [*cli, "--verify"],
            [sys.executable, "-I", "-S", self.root / "tests/full_pack_replay.py"],
        ):
            self.reject(
                [
                    *receiver,
                    request,
                    "--trial",
                    self.trial,
                    "--sha256",
                    receipt["request_sha256"],
                ],
                "Incompatible public case",
            )
        self.reject(
            [*cli, "--prepare", request, "--allow-offline-jpype"], "require --capture"
        )

    def test_profile_changed_after_preflight(self):
        import replay_water as replay

        path = self.root / "changed-request.json"
        output = self.root / "changed-result.json"
        with patch.dict(os.environ, NEQSIM_MCP_PROFILE="ENTERPRISE"):
            ticket = replay.prepare(path, self.trial)
            with patch.object(replay.mcp_stdio, "start") as start:
                session = start.return_value.__enter__.return_value
                session.verified_profile = "STUDY_TEAM"
                with self.assertRaisesRegex(ValueError, "matching verified"):
                    replay.run(
                        output, None, trial=self.trial, request_path=path,
                        request_sha256=ticket["request_sha256"],
                    )
                session.tools.assert_not_called()
        self.assertFalse(output.exists())

    def test_profile_bound_transfer(self):
        cli = [sys.executable, "-I", "-S"]
        request = self.root / "managed-request.json"
        result = self.root / "managed-result.json"
        trial = ["--trial", self.trial]
        prepare = [*cli, self.script, "--prepare", request, *trial]
        mode = {"NEQSIM_MCP_PROFILE": "ENTERPRISE"}
        self.reject(prepare, "Invalid or conflicting", NEQSIM_MCP_PROFILE="ENTERPRIZE")
        self.assertFalse(request.exists())
        ticket = json.loads(
            subprocess.check_output(prepare, env={**self.offline, **mode, "PATH": ""})
        )
        self.assertEqual(ticket["required_profile"], "ENTERPRISE")
        plan = json.loads(request.read_bytes())
        self.assertEqual(plan["schema"], "neqsim.wet-gas.request.v2")
        self.assertEqual(plan["required_profile"], "ENTERPRISE")
        proof = ["--request", request, "--request-sha256", ticket["request_sha256"]]
        capture = [*cli, self.script, "--capture", result, *trial, *proof]
        original = request.read_bytes()
        changed = original.replace(b'"ENTERPRISE"', b'"STUDY_TEAM"')
        request.write_bytes(changed)
        self.reject(capture, "Request SHA-256 mismatch", NEQSIM_MCP_PROFILE="STUDY_TEAM")
        request.write_bytes(original)
        for profile in ("", "DESKTOP_ENGINEER", "STUDY_TEAM", "DIGITAL_TWIN"):
            self.reject(capture, "requires matching", NEQSIM_MCP_PROFILE=profile)
        self.assertFalse(result.exists())
        env = {**os.environ, **mode}
        issued = json.loads(subprocess.check_output(capture, env=env))
        self.assertEqual(issued["verified_profile"], "ENTERPRISE")
        self.check_attachment(result, "local-stdio", issued, proof)
        for receiver in (
            [*cli, self.script, "--verify"],
            [*cli, self.root / "tests/full_pack_replay.py"],
        ):
            verify = [*receiver, result, *trial, "--sha256", issued["artifact_sha256"], *proof]
            self.reject(verify, "requires matching", NEQSIM_MCP_PROFILE="")
            self.reject(verify, "requires matching", NEQSIM_MCP_PROFILE="STUDY_TEAM")
            checked = json.loads(subprocess.check_output(verify, env=env))
            self.assertEqual(checked["verified_profile"], "ENTERPRISE")
            self.assertEqual(checked["request_sha256"], ticket["request_sha256"])
            self.assertEqual(
                checked["wet_gas_water_ppm_mol"], issued["wet_gas_water_ppm_mol"]
            )

    def test_prepared_transfer(self):
        cli = [sys.executable, "-I", "-S", self.script]
        request = self.root / "request.json"
        output = self.root / "completed.json"
        trial = ["--trial", self.trial]
        prepared = json.loads(
            subprocess.check_output(
                [*cli, "--prepare", request, *trial],
                env={**self.offline, "PATH": "", "NEQSIM_MCP_JAR": "missing.jar"},
            )
        )
        digest = prepared["request_sha256"]
        raw = request.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
        proof = ["--request", request, "--request-sha256", digest]
        capture = [*cli, "--capture", output, *trial]
        self.reject([*capture, *proof[:2]], "Supply both")
        self.reject([*capture, *proof[2:]], "Supply both")
        self.reject([*capture, *proof[:-1], "0" * 64], "Request SHA-256 mismatch")
        self.reject([*capture, *proof, "--allow-offline-jpype"], "require local MCP")
        self.reject([*capture, *proof], "Offline mode requires")
        self.reject(
            [
                *capture[:-1],
                ("a" if self.trial[0] != "a" else "b") + self.trial[1:],
                *proof,
            ],
            "differs from the local case",
        )
        for modified in (
            raw.replace(b'"CPA"', b'"PR"'),
            raw.replace(b'"unexecuted"', b'"success"'),
            raw.replace(b"40.0", b"55.0"),
            raw.replace(b'"runFlash"', b'"runProcess"'),
            raw.replace(b'"pvt-agent"', b'"other-agent"'),
            raw.rstrip() + b" extra bytes",
        ):
            self.assertNotEqual(modified, raw)
            request.write_bytes(modified)
            self.reject(
                [*capture, *proof[:-1], hashlib.sha256(modified).hexdigest()],
                "differs from the local case",
            )
        self.assertFalse(output.exists())
        request.write_bytes(raw)
        issued = json.loads(subprocess.check_output([*capture, *proof]))
        self.assertTrue(issued["request_checked"])
        self.assertEqual(issued["request_sha256"], digest)
        self.assertFalse(issued["transfer_checked"])
        self.assertEqual(issued["route"], "local-stdio")
        record = json.loads(output.read_bytes())
        self.assertEqual(record["case"], json.loads(raw)["planned_case"])
        self.assertEqual(record["request_sha256"], digest)
        bad = self.root / "unlinked.json"
        # The receipt authenticates bytes only against a supplied digest.
        # Exercise a sender that recomputed the digest for inconsistent rows.
        self.check_saved_sweep(record, bad, trial, proof)
        self.check_attachment(output, "local-stdio", issued, proof)
        del record["request_sha256"]
        bad.write_text(json.dumps(record))
        for receiver in (
            [*cli, "--verify"],
            [sys.executable, "-I", "-S", self.root / "tests/full_pack_replay.py"],
        ):
            verify = [*receiver, output, *trial, "--sha256", issued["artifact_sha256"]]
            self.reject(verify, "Prepared result requires")
            self.reject(
                [
                    *receiver,
                    bad,
                    *trial,
                    "--sha256",
                    hashlib.sha256(bad.read_bytes()).hexdigest(),
                    *proof,
                ],
                "does not match the prepared request",
            )
            checked = json.loads(subprocess.check_output([*verify, *proof]))
            self.assertTrue(
                checked["request_checked"]
                and checked["trial_checked"]
                and checked["transfer_checked"]
            )
            self.assertEqual(checked["request_sha256"], digest)
            self.assertEqual(
                checked["wet_gas_water_ppm_mol"], issued["wet_gas_water_ppm_mol"]
            )

    def check_attachment(self, path, route, issued, proof=()):
        """Retrieval alone must never count as a solver replay."""
        case = json.loads(path.read_bytes())["case"]
        digest = issued["artifact_sha256"]
        cli = [sys.executable, "-I", "-S"]
        direct = ["--from-jpype"] if route == "local-jpype" else []
        trial = ["--trial", self.trial]
        sha = ["--sha256", digest]
        offline = {"PATH": "", "NEQSIM_MCP_JAR": "must-not-resolve.jar"}
        expected = {
            "operation": "attachment_checked",
            "executed": False,
            "replayed": False,
            "source_route": route,
            "source_engine": case["engine"],
            "source_jar_sha256": case["loaded_runtime_sha256" if direct else "runner_sha256"],
            "artifact_sha256": digest,
            "trial": self.trial,
            "trial_checked": True,
            "request_checked": bool(proof),
        }
        if proof:
            expected["request_sha256"] = proof[-1]
        for script in (self.script, self.root / "tests/full_pack_replay.py"):
            check = [*cli, script, "--check", path, *direct]
            with self.subTest(script=script, route=route):
                actual = subprocess.check_output(
                    [*check, *trial, *sha, *proof], env={**self.offline, **offline}
                )
                self.assertEqual(json.loads(actual), expected)
                self.reject([*check, *sha, *proof], "--trial", **offline)
                self.reject([*check, *trial, *proof], "--sha256", **offline)
                self.reject(
                    [*check, *trial, "--sha256", "0" * 64, *proof],
                    "SHA-256 mismatch",
                    **offline,
                )
                if proof:
                    self.reject([*check, *trial, *sha], "Prepared result", **offline)
                elif direct:
                    self.reject([*check[:-1], *trial, *sha], "Incompatible", **offline)
        self.reject(
            [*cli, self.script, "--check", path, *trial, *sha, "--allow-offline-jpype"],
            "requires --capture",
        )

    def check_without_runner(self, record):
        import replay_water as replay

        # An untagged regression case cannot prove retrieval.
        path = self.root / "trial.json"
        del record["trial"]
        path.write_bytes(json.dumps(record).encode())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        with (
            patch.object(replay, "resolve_jar") as resolve,
            patch.object(replay, "direct_results") as direct,
        ):
            with self.assertRaisesRegex(ValueError, "--trial"):
                replay.run(None, path, digest, check_only=True)
            record["trial"] = self.trial
            record["results"][0]["phases"].reverse()
            path.write_bytes(json.dumps(record).encode())
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            receipt, results = replay.run(None, path, digest, self.trial, check_only=True)
            self.assertIsNone(results)
            self.assertFalse(receipt["replayed"])
            resolve.assert_not_called()
            direct.assert_not_called()

    def check_saved_sweep(self, record, path, trial, proof):
        receivers = (
            [sys.executable, "-I", "-S", self.script, "--verify"],
            [sys.executable, "-I", "-S", self.root / "tests/full_pack_replay.py"],
        )
        last = record["results"][-1]
        # A single phase carrying all the feed closes both balances exactly.
        gas, aqueous = last["phases"]
        empty_phase = [
            dict(gas, mole_fraction=1.0, composition=last["feed_mole_fraction"]),
            dict(aqueous, mole_fraction=0.0),
        ]
        for change, reason in (
            ({"phases": empty_phase}, "positive phase"),
            (
                {"component_residual_mol_per_mol_feed": {"water": 9e-9, "methane": 0.0}},
                "Numerical mismatch",
            ),
            (
                {"temperature_K": record["results"][0]["temperature_K"]},
                "Numerical mismatch",
            ),
            # Much smaller than the tolerance on *calculated* outputs.
            ({"temperature_K": last["temperature_K"] + 1e-9}, "Numerical mismatch"),
            ({"model": "PR-EOS"}, "model or mixing rule"),
            ({"mixing_rule": "CLASSIC"}, "model or mixing rule"),
            ({"warnings": "none"}, "warnings"),
            ({"applicability_warnings": None}, "warnings"),
            (
                {"component_residual_mol_per_mol_feed": {"water": 0.1, "methane": 0.0}},
                "Numerical mismatch",
            ),
            ({"extra": "unrecognized"}, "Field mismatch"),
            ({"phases": {}}, "list of saved phases"),
        ):
            altered = dict(
                record, results=[*record["results"][:-1], {**last, **change}]
            )
            raw = json.dumps(altered).encode()
            path.write_bytes(raw)
            for receiver in receivers:
                with self.subTest(receiver=receiver[3], change=change):
                    self.reject(
                        [
                            *receiver,
                            path,
                            *trial,
                            "--sha256",
                            hashlib.sha256(raw).hexdigest(),
                            *proof,
                        ],
                        reason,
                        PATH="",
                        NEQSIM_MCP_JAR="must-not-resolve.jar",
                    )

    def test_managed_offline_trial_withholds_result_and_solution(self):
        # Hide site packages. Reaching JPype would produce a wheel error
        # instead of the required policy diagnostic.
        for script, target, setting in (
            (
                self.script,
                ["--capture", self.root / "managed.json"],
                {"NEQSIM_MCP_PROFILE": "ENTERPRISE"},
            ),
            (
                self.scripts / "water_lab.py",
                [self.root / "managed-lab"],
                {"NEQSIM_MCP_API_KEY": "synthetic-private-marker"},
            ),
        ):
            with self.subTest(script=script.name):
                command = [sys.executable, "-I", "-S", script, *target]
                error = self.reject(
                    [*command, "--trial", self.trial, "--allow-offline-jpype"],
                    "requires local MCP",
                    **setting,
                )
                self.assertNotIn("synthetic-private-marker", error)
                self.assertFalse(target[-1].exists())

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

    def test_flash_evidence_before_capture(self):
        import replay_water as replay

        # Mutate a real response without repeating the solver for each fault.
        request = replay.contract()["requests"][0]
        with replay.mcp_stdio.start("java") as session:
            session.tools()
            raw = replay.mcp_stdio.invoke(session, "runFlash", request)
        replay.extract(raw, request)
        good = json.loads(raw["content"][0]["text"])
        origin = good["provenance"]
        for change in (
            {"tool": "runProcess"},
            {"validation": {"valid": False}},
            {"autoValidation": {"passed": True, "errors": 1}},
            {"provenance": dict(origin, convergence={"converged": False})},
            # Python compares 1 equal to True, even inside nested dictionaries.
            {
                "provenance": dict(
                    origin, convergence=dict(origin["convergence"], converged=1)
                )
            },
            {"provenance": dict(origin, engine="other")},
            {"provenance": dict(origin, resultOrigin="cached")},
            {"provenance": dict(origin, thermodynamicModel="PR")},
            {"provenance": dict(origin, model="SRK")},
            {"flash": dict(good["flash"], model="PR")},
        ):
            bad = {**good, **change}
            text = {"type": "text", "text": json.dumps(bad)}
            with self.subTest(field=next(iter(change))):
                with self.assertRaises(ValueError):
                    replay.extract({"content": [text]}, request)
                with self.assertRaises(ValueError):
                    replay.extract(dict(raw, structuredContent=bad), request)
                with self.assertRaises(ValueError):
                    replay.extract(
                        {"structuredContent": good, "content": [text]}, request
                    )

    def test_no_retry_after_startup(self):
        import replay_water as replay

        with (
            patch.object(replay, "resolve_jar"),
            patch.object(replay, "verified", return_value=True),
            patch.object(replay.mcp_stdio, "start") as start,
            patch.object(replay, "direct_results") as direct,
        ):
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
        self.assertEqual(receipt["execution_engine"], receipt["source_engine"])
        self.assertEqual(receipt["execution_jar_sha256"], receipt["source_jar_sha256"])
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
        self.check_without_runner(json.loads(path.read_bytes()))

    def test_offline_check_rejects_mixed_full_pack_runtime(self):
        # A real wheel capture must never qualify an unrelated receiver.
        path = self.root / "runtime.json"
        ticket = json.loads(subprocess.check_output([*self.capture, path], env=self.offline))
        kit = self.root / "other-kit"
        (kit / "tests").mkdir(parents=True)
        (kit / "dist").mkdir()
        script = kit / "tests/full_pack_replay.py"
        shutil.copyfile(self.root / "tests/full_pack_replay.py", script)
        args = [sys.executable, "-I", "-S", script, self.root / "session", path,
                "--from-jpype", "--trial", self.trial, "--sha256", ticket["artifact_sha256"]]
        files = ("sources.json", "neqsim/plugin.json", "neqsim-community/plugin.json",
                 "neqsim/mcp.json", "neqsim/servers/NeqsimMcpLauncher.java",
                 "neqsim/servers/neqsim-mcp-server.properties")
        with ZipFile(self.root / "dist/neqsim-public-packs.zip") as archive:
            entries = {name: archive.read(name) for name in files}
        for name in files[3:]:
            with self.subTest(member=name):
                with ZipFile(kit / "dist/neqsim-public-packs.zip", "w") as bundle:
                    for key, data in entries.items():
                        if key == name:
                            data = b"version=3.32.0\n" if key.endswith(".properties") else data + b"\n"
                        bundle.writestr(key, data)
                for flags in (["--check"], []):
                    self.reject([*args, *flags], "full pack runtime", PATH="",
                                NEQSIM_MCP_JAR="must-not-resolve.jar")

        # The launcher alone used to produce an attachment receipt. Require the
        # rendered workflows and the actual modules on both paths before Java.
        with ZipFile(self.root / "dist/neqsim-public-packs.zip") as archive:
            for key in archive.namelist():
                if key.startswith((
                    "neqsim-community/agents/pvt-agent.md",
                    "neqsim-community/com.github.copilot/agents/pvt-agent.agent.md",
                    "neqsim-community/skills/neqsim-fluid-quality-check/",
                    "neqsim-community/skills/neqsim-thermoml-experimental-data/",
                )):
                    entries[key] = archive.read(key)
        prefix = "neqsim-community/skills/"
        for changed in (
            "neqsim-community/agents/pvt-agent.md",
            "neqsim-community/com.github.copilot/agents/pvt-agent.agent.md",
            prefix + "neqsim-fluid-quality-check/SKILL.md",
            prefix + "neqsim-fluid-quality-check/src/fluid_quality_check/checker.py",
            prefix + "neqsim-thermoml-experimental-data/src/thermoml_experimental_data/units.py",
        ):
            with self.subTest(dependency=changed):
                with ZipFile(kit / "dist/neqsim-public-packs.zip", "w") as bundle:
                    for key, data in entries.items():
                        if key == changed:
                            if key.endswith(".md"):
                                continue
                            data = b"raise AssertionError('must not import')"
                        bundle.writestr(key, data)
                for flags in (["--check"], []):
                    error = self.reject([*args, *flags], "full pack dependency", PATH="",
                                        NEQSIM_MCP_JAR="must-not-resolve.jar")
                    self.assertIn(changed, error)
                    self.assertNotIn("must not import", error)

    def test_matching_index_cannot_authorize_a_different_runner(self):
        with patch.object(sys, "path", [str(self.root / "tests"), *sys.path]):
            from full_pack_replay import check_runtime

        full = self.root / "wrong-release"
        core = full / "neqsim"
        refs = full / "refs"
        refs.mkdir(parents=True)
        members = ["neqsim/mcp.json", "neqsim/servers/NeqsimMcpLauncher.java",
                   "neqsim/servers/neqsim-mcp-server.properties"]
        with ZipFile(self.root / "dist/neqsim-public-packs.zip") as archive:
            archive.extractall(full, members)
        index = json.loads((self.scripts.parent / "references/public-pack.json").read_bytes())
        for key, data, message in (
            (members[0], b'{"mcpServers":{"neqsim":{"type":"http"}}}', "command"),
            (members[2], b"version=3.32.0\n", "properties"),
        ):
            path = full / key
            original = path.read_bytes()
            path.write_bytes(data)
            paired = {**index, key: [len(data), hashlib.sha256(data).hexdigest()]}
            (refs / "public-pack.json").write_text(json.dumps(paired))
            with self.assertRaisesRegex(ValueError, "full pack runtime " + message):
                check_runtime(core, refs, members)
            path.write_bytes(original)

    def test_offline_runtime_receipt(self):
        import replay_water as replay

        path = self.root / "offline-runtime.json"
        ticket = json.loads(subprocess.check_output([*self.capture, path], env=self.offline))
        self.assertEqual(ticket["source_engine"], replay.WHEEL_RELEASE)
        self.assertEqual(ticket["execution_engine"], replay.WHEEL_RELEASE)
        self.assertEqual(ticket["source_jar_sha256"], replay.WHEEL_JAR_SHA256)
        self.assertEqual(ticket["execution_jar_sha256"], replay.WHEEL_JAR_SHA256)
        self.check_attachment(path, "local-jpype", ticket)

    def test_transfer(self):
        import replay_water as replay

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
        self.check_attachment(path, "local-jpype", receipt)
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
            self.assertEqual(verified["source_engine"], replay.WHEEL_RELEASE)
            self.assertEqual(verified["source_jar_sha256"], replay.WHEEL_JAR_SHA256)
            self.assertEqual(verified["execution_engine"], replay.RELEASE)
            self.assertEqual(verified["execution_jar_sha256"], replay.SHA256)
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
            check=False,
        )
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse(failed.stdout)
        self.assertIn("Numerical mismatch", failed.stderr)


if __name__ == "__main__":
    unittest.main()
