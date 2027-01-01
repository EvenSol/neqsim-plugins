"""Check CLI failure signaling without a server."""

import asyncio
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parents[1]
        / "plugins/neqsim/skills/neqsim/scripts"
    ),
)
from mcp_session import response_failed, java_environment
from mcp_stdio import engineering_failed
from unittest.mock import AsyncMock, patch
import local_first
from mcp_session import available_tools


class StdioTimeoutTest(unittest.TestCase):
    def test_per_request_timeout(self):
        import mcp_stdio

        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(mcp_stdio.start("java", jar="runner.jar").timeout, 120)
            os.environ["NEQSIM_MCP_TIMEOUT_SECONDS"] = "300"
            session = mcp_stdio.start("java", jar="runner.jar")
            self.assertEqual(session.timeout, 300)
            self.assertNotIn("NEQSIM_MCP_TIMEOUT_SECONDS", session.env)

    def test_invalid_timeout_fails_before_startup(self):
        import mcp_stdio

        with patch.dict(os.environ), patch.object(mcp_stdio, "resolve_jar") as resolve:
            for value in ("", "0", "-1", "1.5", "inf", "9" * 50):
                with self.subTest(value=value):
                    os.environ["NEQSIM_MCP_TIMEOUT_SECONDS"] = value
                    with self.assertRaisesRegex(ValueError, "NEQSIM_MCP_TIMEOUT_SECONDS"):
                        mcp_stdio.start("java")
            resolve.assert_not_called()

    def test_timeout_identifies_limit_without_retrying(self):
        import mcp_stdio
        import queue

        session = mcp_stdio.StdioSession(["java"], timeout=300)
        with (
            patch("mcp_stdio.time.monotonic", return_value=100.0),
            patch.object(session, "send") as send,
            patch.object(session.messages, "get", side_effect=queue.Empty) as get,
        ):
            with self.assertRaisesRegex(
                RuntimeError, "timed out after 300.*Do not retry automatically"
            ):
                mcp_stdio.invoke(session, "runProcess", {})
            send.assert_called_once()
            get.assert_called_once()
            self.assertEqual(get.call_args.kwargs["timeout"], 300)

    def test_other_transport_failure_is_not_a_timeout(self):
        import mcp_stdio

        session = mcp_stdio.StdioSession(["java"])
        with patch.object(session, "send", side_effect=BrokenPipeError):
            with self.assertRaisesRegex(RuntimeError, "invocation failed"):
                mcp_stdio.invoke(session, "runProcess", {})


class EnvelopeTest(unittest.TestCase):
    def test_envelope_feed_and_options(self):
        from mcp_session import validate_arguments, check_flash_fields

        name = "getPhaseEnvelope"
        schema = {
            "properties": {
                "components": {"type": ["object", "string"]},
                "eos": {"type": "string"},
            },
            "required": ["components", "eos"],
        }
        tool = {"inputSchema": schema}
        feed = {"methane": 0.99999999, "ethane": 1e-8, "propane": 0}
        for components in (feed, json.dumps(feed)):
            request = dict(components=components, eos="SRK")
            validate_arguments(name, request)
            check_flash_fields(name, request, tool)
            with self.assertRaisesRegex(ValueError, "mixingRule"):
                check_flash_fields(name, dict(request, mixingRule=7), tool)
            with self.assertRaisesRegex(ValueError, "Missing required"):
                check_flash_fields(name, dict(components=components), tool)
        for bad in (
            {"methane": 0.85},
            '{"methane":0.8,"methane":1}',
            {"methane": True},
        ):
            with self.assertRaises(ValueError):
                validate_arguments(name, dict(components=bad, eos="PR"))

    def test_empty_trimmed_and_conflicting_envelopes(self):
        data = dict(
            model="SRK",
            numberOfPoints=1,
            envelope=[
                {
                    "branch": "dew",
                    "temperature_K": 183,
                    "temperature_C": -90.15,
                    "pressure_bara": 1.2,
                }
            ],
        )

        def check(failed, body=data, **changes):
            result = dict(
                status="success", tool="getPhaseEnvelope", data=body, **changes
            )
            text = json.dumps(result)
            self.assertEqual(
                failed,
                engineering_failed({"content": [{"type": "text", "text": text}]}),
            )
            self.assertEqual(
                failed,
                response_failed(
                    SimpleNamespace(isError=False, content=[], structuredContent=result)
                ),
            )

        check(False)
        check(
            True,
            dict(data, envelope=[], numberOfPoints=0),
            qualityGate={"verdict": "warning"},
        )
        check(True, dict(data, numberOfPoints=2))
        check(True, truncation={"truncated": True})
        check(True, model="PR")
        check(True, envelope=[])
        check(True, dict(data, envelope=[{"branch": "dew"}]))


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.case = {"temperature": {"value": 20, "unit": "C"}, "pressure": 40}
        self.batch = {
            "components": {"methane": 0.9, "water": 0.1},
            "eos": "CPA",
            "flashType": "TP",
            "cases": [self.case, dict(self.case, model="PR")],
        }

    @staticmethod
    def fluid():
        return {
            "composition": {
                "gas": {"water": {"value": "0.001", "unit": "mole fraction"}}
            },
            "conditions": {"overall": {"temperature": {"value": "20", "unit": "C"}}},
            "properties": {"density_kgm3": 31.7},
        }

    def test_batch_overrides_before_startup(self):
        for change in (
            {"eos": "PR"},
            {"temperature": 25, "temperatureUnit": "C"},
            {"pressure": 40, "pressureUnit": "barg"},
            {"pressure": {"value": 40, "units": "barg"}},
            {"components": {"methane": 0.9, "water": 0.01}},
            {"components": {"methane": True}},
            {"components": '{"methane":1}'},
            {"flashType": "PH"},
            {"entropy": 1},
            {"temperature": {"value": True, "unit": "C"}},
            {"mixingRule": ""},
        ):
            cases = [self.case, {**self.case, **change}]
            for wire in (cases, json.dumps(cases)):
                with (
                    self.subTest(change=change),
                    patch("mcp_session.sdk_supported") as sdk,
                ):
                    with self.assertRaisesRegex(ValueError, r"cases\[1\]"):
                        asyncio.run(
                            local_first.execute(
                                "runBatch", dict(self.batch, cases=wire)
                            )
                        )
                    sdk.assert_not_called()

    def test_encoded_batch_and_feed(self):
        from mcp_session import validate_arguments, check_flash_fields

        for change in (
            {"cases": '[{"model":"CPA","model":"PR"}]'},
            {"cases": '[{"components":{"methane":1e999}}]'},
            {"components": '{"methane":1,"methane":0}'},
            {"cases": []},
            {"cases": [self.case] * 501},
            {"cases": "{}"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_arguments("runBatch", {**self.batch, **change})
        tool = {"inputSchema": {"properties": {k: {} for k in self.batch}}}
        with self.assertRaisesRegex(ValueError, "runBatch: mixingRule"):
            check_flash_fields("runBatch", dict(self.batch, mixingRule=1), tool)
        cases = [
            dict(self.case, flashType=k, **{q: {"value": 1, "unit": u}})
            for k, q, u in (
                ("PH", "enthalpy", "J/mol"),
                ("PS", "entropy", "J/molK"),
                ("TV", "volume", "m3/mol"),
            )
        ]
        for wire in (cases, json.dumps(cases)):
            args = dict(
                self.batch, components=json.dumps(self.batch["components"]), cases=wire
            )
            before = json.dumps(args)
            validate_arguments("runBatch", args)
            self.assertEqual(json.dumps(args), before)
        validate_arguments("runBatch", dict(self.batch, cases=[self.case] * 500))

    def test_batch_receipt_must_account_for_each_requested_flash(self):
        rows = [
            {
                "caseIndex": i,
                "fluid": self.fluid(),
                "status": "success",
                "flash": {"model": model, "flashType": "TP"},
                "provenance": {"model": model, "converged": True},
                "qualityGate": {"verdict": "warning" if i else "passed"},
            }
            for i, model in enumerate(("CPA", "PR"))
        ]
        summary = {"totalCases": 2, "failed": 0, "succeeded": 2}

        def check(failed, **changes):
            payload = {
                "status": "success",
                "summary": summary,
                "results": rows,
                **changes,
            }
            sdk = SimpleNamespace(isError=False, content=[], structuredContent=payload)
            stdio = {"content": [{"type": "text", "text": json.dumps(payload)}]}
            self.assertEqual(response_failed(sdk, batch=self.batch), failed)
            self.assertEqual(engineering_failed(stdio, batch=self.batch), failed)

        check(False)
        # Actual alpha.2 response: nested summary, top-level result rows.
        check(False, data={"summary": summary})
        check(False, data={"summary": summary, "results": rows})
        check(True, data={"summary": summary, "results": None})
        check(True, data={"summary": dict(summary, succeeded=1)})
        check(True, results=None, data={"summary": summary})
        check(True, status="partial")
        check(
            True, results=[{k: v for k, v in rows[0].items() if k != "fluid"}, rows[1]]
        )
        check(True, results=[dict(rows[0], fluid={}), rows[1]])
        conflict = {
            "flash": rows[0]["flash"],
            "fluid": dict(self.fluid(), composition={"other": {}}),
        }
        check(True, results=[dict(rows[0], data=conflict), rows[1]])
        original = {"summary": summary, "status": "success", "results": rows}
        other = dict(original, results=[rows[0], dict(rows[1], warnings=["review"])])
        self.assertTrue(
            engineering_failed(
                {
                    "structuredContent": original,
                    "content": [{"type": "text", "text": json.dumps(other)}],
                },
                batch=self.batch,
            )
        )
        check(True, truncation={"truncated": True})
        check(True, results=[dict(rows[0], truncation={"truncated": True}), rows[1]])
        check(True, summary=dict(summary, failed=1))
        check(True, results=rows[:1])
        check(True, results=rows[::-1])
        check(True, data={"summary": summary, "results": []})
        for change in (
            {"caseIndex": True},
            {"caseIndex": 0},
            {"status": "error"},
            {"flash": rows[0]["flash"]},
            {"flash": {"model": "PR", "flashType": "PS"}},
            {"qualityGate": {"verdict": "failed"}},
            {"provenance": {"model": "PR", "converged": False}},
            {"provenance": rows[0]["provenance"]},
        ):
            with self.subTest(change=change):
                check(True, results=[rows[0], {**rows[1], **change}])

    def test_chunk_signature_ignores_clock_and_phase_order_only(self):
        from copy import deepcopy
        from mcp_stdio import chunk_signature

        row = {
            "fluid": self.fluid(),
            "flash": {"phases": ["gas", "aqueous"]},
            "provenance": {
                "timestamp": "before",
                "computationTimeMs": 100,
                "model": "CPA",
            },
            "warnings": ["check water"],
        }
        original = chunk_signature([{"results": [row]}])
        repeat = deepcopy(row)
        repeat["provenance"].update(timestamp="later", computationTimeMs=2)
        repeat["flash"]["phases"].reverse()
        self.assertEqual(original, chunk_signature([{"results": [repeat]}]))
        summary = {"totalCases": 1, "succeeded": 1, "failed": 0}
        duplicate = {"summary": summary, "results": [row]}
        compact = {"summary": summary, "results": [row], "data": {"summary": summary}}
        self.assertEqual(
            chunk_signature([dict(duplicate, data=duplicate)]),
            chunk_signature([compact]),
        )
        hidden = dict(row, warnings=[], data={"warnings": row["warnings"]})
        self.assertNotEqual(original, chunk_signature([{"results": [hidden]}]))
        for path, value in (
            (("warnings",), []),
            (("provenance", "model"), "PR"),
            (("fluid", "composition", "gas", "water", "value"), "0.002"),
            (("fluid", "conditions", "overall", "temperature", "unit"), "K"),
            (("fluid", "properties", "density_kgm3"), 31.8),
        ):
            altered = deepcopy(row)
            parent = altered
            for key in path[:-1]:
                parent = parent[key]
            parent[path[-1]] = value
            self.assertNotEqual(original, chunk_signature([{"results": [altered]}]))

    def test_replay_stops_at_first_failed_or_inconsistent_group(self):
        import mcp_stdio

        tool = {"inputSchema": {"properties": {k: {} for k in self.batch}}}
        with (
            patch("mcp_stdio.shutil.which", return_value="java"),
            patch("mcp_stdio.resolve_jar"),
            patch("mcp_stdio.verified", return_value=False) as verified,
            patch("mcp_stdio.start") as start,
        ):
            with self.assertRaisesRegex(ValueError, "pinned"):
                mcp_stdio.replay_chunks(self.batch, 1, [b"a", b"b"])
            start.assert_not_called()
            verified.return_value = True
            session = start.return_value.__enter__.return_value
            session.tools.return_value = {"runBatch": tool}
            session.request.return_value = {"isError": True}
            with self.assertRaisesRegex(RuntimeError, "offset 0"):
                mcp_stdio.replay_chunks(self.batch, 1, [b"a", b"b"])
            session.request.assert_called_once()
            session.request.reset_mock()
            session.request.side_effect = TimeoutError("lost reply")
            with self.assertRaisesRegex(RuntimeError, "Do not retry"):
                mcp_stdio.replay_chunks(self.batch, 1, [b"a", b"b"])
            session.request.assert_called_once()

    def test_chunk_failure_stops_without_replay_or_publication(self):
        from tempfile import TemporaryDirectory
        import mcp_stdio

        batch = dict(self.batch, cases=[self.case] * 3)
        schema = {"inputSchema": {"properties": {k: {} for k in batch}}}
        ok = {
            "structuredContent": {
                "status": "success",
                "summary": {"totalCases": 1, "succeeded": 1, "failed": 0},
                "results": [
                    {
                        "caseIndex": 0,
                        "fluid": self.fluid(),
                        "status": "success",
                        "flash": {"model": "CPA", "flashType": "TP"},
                        "qualityGate": {"verdict": "passed"},
                        "provenance": {"model": "CPA", "converged": True},
                    }
                ],
            }
        }
        for failure in (
            {"isError": True},
            {
                "structuredContent": {
                    "status": "success",
                    "truncation": {"truncated": True},
                }
            },
            TimeoutError("lost reply"),
        ):
            with (
                self.subTest(failure=failure),
                TemporaryDirectory() as tmp,
                patch("mcp_stdio.resolve_jar", return_value=Path(__file__)),
                patch("mcp_stdio.start") as start,
            ):
                output = Path(tmp) / "study.jsonl"
                session = start.return_value.__enter__.return_value
                session.tools.return_value = {"runBatch": schema}
                session.request.side_effect = [ok, failure, ok]
                with self.assertRaises(RuntimeError):
                    mcp_stdio.capture_chunks("java", batch, 1, output)
                self.assertEqual(session.request.call_count, 2)
                self.assertEqual(start.call_count, 1)
                self.assertEqual(list(Path(tmp).iterdir()), [])
                session.request.reset_mock()
                session.request.side_effect = [ok] * 3
                start.return_value.__exit__.side_effect = TimeoutError("cleanup")
                with self.assertRaises(TimeoutError):
                    mcp_stdio.capture_chunks("java", batch, 1, output)
                self.assertEqual(session.request.call_count, 3)
                self.assertFalse(output.exists())

    def test_chunk_cli_validates_every_case_before_startup(self):
        from tempfile import TemporaryDirectory
        import io
        import mcp_stdio

        with TemporaryDirectory() as tmp, patch("mcp_stdio.start") as start:
            output = Path(tmp) / "study.jsonl"
            bad = dict(
                self.batch, cases=[self.case, dict(self.case, temperatureUnit="C")]
            )
            for size, request in (("0", self.batch), ("501", self.batch), ("1", bad)):
                with (
                    patch(
                        "sys.argv",
                        [
                            "mcp_stdio.py",
                            "--call",
                            "runBatch",
                            "--output",
                            str(output),
                            "--chunk-size",
                            size,
                        ],
                    ),
                    patch("sys.stdin", io.StringIO(json.dumps(request))),
                    patch("sys.stderr", io.StringIO()),
                    self.assertRaises((SystemExit, ValueError)),
                ):
                    mcp_stdio.main()
            start.assert_not_called()
            self.assertFalse(output.exists())
            output.write_text("keep")
            with self.assertRaises(FileExistsError):
                mcp_stdio.capture_chunks("java", self.batch, 1, output)
            self.assertEqual(output.read_text(), "keep")


class StatusTest(unittest.TestCase):

    def test_feed_basis_checked_before_discovery_or_fallback(self):
        from mcp_session import validate_arguments

        for feed in (
            {},
            {"": 1},
            {"methane": True},
            {"methane": "1"},
            {"methane": 0.9, "water": 0.01},
            {"methane": 90, "water": 10},
            {"methane": 1.1, "water": -0.1},
            {"methane": 0.999998},
            {"methane": float("nan")},
        ):
            for wire in (feed, json.dumps(feed)):
                with (
                    self.subTest(feed=wire),
                    patch("mcp_session.sdk_supported") as sdk,
                    patch.object(local_first, "direct_lab") as direct,
                    self.assertRaises(ValueError),
                ):
                    asyncio.run(local_first.execute("runFlash", {"components": wire}))
                sdk.assert_not_called()
                direct.assert_not_called()
        for feed in (
            {"methane": 1, "water": 0},
            {"methane": 0.9999995},
            {"methane": 1 - 1e-12, "water": 1e-12},
        ):
            original = feed.copy()
            validate_arguments("runFlash", {"components": feed})
            self.assertEqual(feed, original)

    def test_flash_fields_follow_live_schema(self):
        from mcp_session import check_flash_fields

        schema = {
            "properties": {"pressure": {"type": "number"}, "eos": {"type": "string"}},
            "required": ["pressure"],
        }
        for tool in ({"inputSchema": schema}, SimpleNamespace(inputSchema=schema)):
            for case in (
                {},
                {"pressure": False},
                {"pressure": float("inf")},
                {"pressure": "40"},
                {"pressure": 40, "eos": " "},
                {"pressure": 40, "mixingRule": 1},
            ):
                with self.subTest(case=case), self.assertRaises(ValueError):
                    check_flash_fields("runFlash", case, tool)
        with self.assertRaisesRegex(ValueError, "input schema"):
            check_flash_fields("runFlash", {}, {})
        schema["properties"]["mixingRule"] = {"type": "number"}
        check_flash_fields(
            "runFlash", {"pressure": 40, "mixingRule": 1}, {"inputSchema": schema}
        )
        check_flash_fields("other", {"pressure": "custom"}, {})

    def test_ignored_option_never_dispatches_or_takes_fallback(self):
        case = {"pressure": 40, "mixingRule": 1}
        schema = {"properties": {"pressure": {"type": "number"}}}
        with (
            patch("mcp_session.sdk_supported", return_value=True) as sdk,
            patch("mcp_session.open_session") as start,
            patch(
                "mcp_session.available_tools",
                return_value={"runFlash": SimpleNamespace(inputSchema=schema)},
            ),
            patch.object(local_first, "direct_lab") as direct,
            patch("mcp_stdio.shutil.which", return_value="java"),
            patch("mcp_stdio.start") as bundled,
        ):
            stub = bundled.return_value.__enter__.return_value
            stub.tools.return_value = {"runFlash": {"inputSchema": schema}}
            for enabled in (True, False):
                sdk.return_value = enabled
                with self.assertRaisesRegex(ValueError, "mixingRule"):
                    asyncio.run(local_first.execute("runFlash", case))
            start.return_value.__aenter__.return_value.call_tool.assert_not_called()
            stub.request.assert_not_called()
            direct.assert_not_called()

    def test_public_fallback_matches_physics_not_json_format(self):
        import flash

        fixture = (
            Path(local_first.__file__).resolve().parents[1]
            / "references/methane-water.json"
        )
        case = json.loads(fixture.read_text())
        for feed in (
            case["components"],
            {"water": 0.1, "methane": 0.9},
            '{"water": 0.1, "methane": 0.9}',
        ):
            for t in (293.15, 298.15, 303.15):
                self.assertEqual(
                    flash.lab_temperature(dict(case, components=feed, temperature=t)), t
                )
        for change in (
            {"components": {"methane": 0.7, "water": 0.3}},
            {"components": {"methane": 0.9, "water": 0.1, "ethane": 0.0}},
            {"components": '{"water":0.2,"water":0.1,"methane":0.9}'},
            {"temperature": True},
            {"temperature": 293.14},
            {"temperature": 303.16},
            {"temperatureUnit": "C"},
            {"pressure": 55},
            {"pressureUnit": "barg"},
            {"flashType": "PH"},
            {"eos": "PR"},
            {"mixingRule": 1},
        ):
            with (
                self.subTest(change=change),
                patch.object(flash, "verified_engine") as engine,
            ):
                with self.assertRaises(ValueError):
                    local_first.direct_lab({**case, **change}, "startup unavailable")
                engine.assert_not_called()

    def test_wrong_wheel_rejected_before_engine_start(self):
        import flash

        with patch.object(flash, "version", return_value="3.30.0"):
            with self.assertRaisesRegex(ValueError, "pinned neqsim"):
                flash.verified_engine()

    def test_managed_startup_failure_never_invokes_direct_lab(self):
        # A missing runner supplies no evidence that the profile permits a
        # direct calculation. Use a spy so a regression never runs the wheel.
        for sdk in (False, True):
            with (
                self.subTest(sdk=sdk),
                patch.dict(
                    os.environ, {"NEQSIM_MCP_PROFILE": "ENTERPRISE"}, clear=True
                ),
                patch("mcp_session.sdk_supported", return_value=sdk),
                patch("mcp_session.shutil.which", return_value=None),
                patch.object(local_first, "direct_lab") as direct,
                patch("mcp_session.urlopen") as download,
            ):
                with self.assertRaisesRegex(RuntimeError, "requires local MCP"):
                    asyncio.run(local_first.execute("runFlash", {}))
                direct.assert_not_called()
                download.assert_not_called()

    def test_fallback_respects_managed_settings(self):
        for key, value in (
            ("NEQSIM_MCP_PROFILE", " study_team "),
            ("NEQSIM_MCP_PROFILE", "DIGITAL_TWIN"),
            ("NEQSIM_MCP_PROFILE", "unknown"),
            ("NEQSIM_MCP_API_KEY", "synthetic"),
            ("NEQSIM_MCP_ADMIN_TOKEN", "synthetic"),
            ("QUARKUS_PROFILE", "enterprise"),
            ("JAVA_TOOL_OPTIONS", "-Xmx512m -Dneqsim.mcp.profile=ENTERPRISE"),
            ("JDK_JAVA_OPTIONS", "-Dquarkus.profile=enterprise"),
            ("_JAVA_OPTIONS", "-Dneqsim.mcp.apiKey=synthetic"),
            ("NEQSIM_MCP_JAVA_OPTS", "-Dneqsim.mcp.adminToken=synthetic"),
        ):
            with (
                self.subTest(setting=key),
                patch.dict(os.environ, {key: value}, clear=True),
            ):
                self.assertFalse(local_first.lab_allowed())
        with patch.dict(
            os.environ,
            {
                "NEQSIM_MCP_PROFILE": "desktop_engineer",
                "JAVA_TOOL_OPTIONS": "-Xmx512m",
                "NEQSIM_OFFLINE": "1",
            },
            clear=True,
        ):
            self.assertTrue(local_first.lab_allowed())

    def test_unsafe_launch_settings_stop_before_download_or_fallback(self):
        import mcp_session
        import mcp_stdio

        marker = "fictional-value"
        for settings in (
            {"NEQSIM_MCP_PROFILE": marker},
            {"_JAVA_OPTIONS": "-Dneqsim.mcp.profile=ENTERPRISE"},
            {"NEQSIM_MCP_JAVA_OPTS": "-Dneqsim.mcp.profile=STUDY_TEAM"},
            {"JAVA_TOOL_OPTIONS": "-Dneqsim.mcp.profile=ENTERPRIZE"},
            {
                "NEQSIM_MCP_PROFILE": "ENTERPRISE",
                "JDK_JAVA_OPTIONS": "-Dneqsim.mcp.profile=DESKTOP_ENGINEER",
            },
            {"JAVA_TOOL_OPTIONS": "-Dneqsim.mcp.adminToken=" + marker},
            {"JDK_JAVA_OPTIONS": '-D"neqsim.mcp.apiKey"=' + marker},
            {"NEQSIM_MCP_JAVA_OPTS": "-Dneqsim.mcp.apiKey=" + marker},
        ):
            with (
                self.subTest(keys=list(settings)),
                patch.dict(os.environ, settings, clear=True),
                patch("mcp_session.urlopen") as download,
                patch("subprocess.Popen") as launch,
            ):
                self.assertFalse(local_first.lab_allowed())
                for check in (
                    mcp_session.resolve_jar,
                    java_environment,
                    lambda: mcp_stdio.doctor("java"),
                    lambda: mcp_stdio.start("java", jar=Path("runner.jar")),
                ):
                    with self.assertRaisesRegex(ValueError, "local MCP") as raised:
                        check()
                    self.assertNotIn(marker, str(raised.exception))
                download.assert_not_called()
                launch.assert_not_called()

    def test_managed_launch_keeps_supported_settings(self):
        for key in ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS"):
            settings = {
                key: "-Xmx512m -Dneqsim.mcp.profile=ENTERPRISE",
                "NEQSIM_MCP_PROFILE": " enterprise ",
                "NEQSIM_MCP_ADMIN_TOKEN": "synthetic",
            }
            with patch.dict(os.environ, settings, clear=True):
                env = java_environment()
                self.assertEqual(env[key], settings[key])
                self.assertEqual(env["NEQSIM_MCP_PROFILE"], "ENTERPRISE")
                self.assertEqual(env["NEQSIM_MCP_ADMIN_TOKEN"], "synthetic")
                self.assertFalse(local_first.lab_allowed())

    def test_configured_session_checks_mode_before_disclosing_inputs(self):
        import mcp_session
        import mcp_stdio

        # A previous process may have passed. Only the current process
        # can confirm its own mode. No case arguments belong in this call.
        with (
            patch.dict(os.environ, {"NEQSIM_MCP_PROFILE": "ENTERPRISE"}),
            patch.object(mcp_session, "sdk_supported", return_value=False),
            patch.object(mcp_stdio, "resolve_jar", return_value="synthetic.jar"),
            patch("mcp_stdio.shutil.which", return_value="java"),
            patch("subprocess.Popen") as child,
            patch.object(mcp_stdio.StdioSession, "send"),
            patch.object(mcp_stdio.StdioSession, "request") as request,
            patch.object(local_first, "direct_lab") as direct,
        ):
            child.return_value.stdout = []

            def reply(method, params=None):
                if method == "initialize":
                    return {"protocolVersion": "2025-03-26"}
                if method == "tools/list":
                    schema = {"properties": {"pressure": {"type": "number"}}}
                    return {"tools": [{"name": "runFlash", "inputSchema": schema}]}
                return {"isError": True, "content": [{"type": "text", "text": "private"}]}

            request.side_effect = reply
            with self.assertRaisesRegex(RuntimeError, "verify local MCP profile"):
                asyncio.run(local_first.execute("runFlash", {"pressure": 40}))
            self.assertEqual(request.call_count, 2)
            request.assert_called_with(
                "tools/call",
                {
                    "name": "manageIndustrialProfile",
                    "arguments": {"profileJson": {"action": "getActive"}},
                },
            )
            child.return_value.wait.assert_called_once()
            direct.assert_not_called()

    def test_profile_requires_consistent_evidence(self):
        from mcp_session import require_active_profile

        mode = "ENTERPRISE"
        valid = {
            "tool": "manageIndustrialProfile",
            "status": "success",
            "activeMode": mode,
            "data": {"activeMode": mode},
            "validation": {"valid": True},
            "qualityGate": {"verdict": "passed"},
        }
        text = [{"type": "text", "text": json.dumps(valid)}]
        require_active_profile({"content": text, "structuredContent": valid}, mode)
        for change in (
            {"activeMode": "DESKTOP_ENGINEER"},
            {"data": {"activeMode": "STUDY_TEAM"}},
            {"tool": "runFlash"},
            {"validation": {"valid": False}},
            {"qualityGate": {"verdict": "blocked"}},
            {"status": "approval_required"},
            {"data": {}},
        ):
            with self.subTest(change=change), self.assertRaises(RuntimeError):
                require_active_profile({"structuredContent": {**valid, **change}}, mode)
        for reply in (
            {},
            {"isError": True, "content": text},
            {"structuredContent": valid, "content": [{"type": "text", "text": "{}"}]},
            {"content": [{"type": "text", "text": '{"status":"failed","status":"success"}'}]},
        ):
            with self.subTest(reply=reply), self.assertRaises((RuntimeError, ValueError)):
                require_active_profile(reply, mode)

    def test_sdk_withholds_case_on_unconfirmed_mode(self):
        from unittest.mock import MagicMock

        sdk = MagicMock()
        transport = MagicMock()
        transport.stdio_client.return_value.__aenter__.return_value = (None, None)
        session = sdk.ClientSession.return_value.__aenter__.return_value
        session.initialize = AsyncMock()
        session.call_tool = AsyncMock(return_value=MagicMock())
        session.list_tools = AsyncMock()
        with (
            patch.dict(os.environ, {"NEQSIM_MCP_PROFILE": "ENTERPRISE"}),
            patch.dict(sys.modules, {"mcp": sdk, "mcp.client.stdio": transport}),
            patch("mcp_session.sdk_supported", return_value=True),
            patch("mcp_session.resolve_jar", return_value="synthetic.jar"),
            patch("mcp_session.shutil.which", return_value="java"),
            patch.object(local_first, "direct_lab") as direct,
        ):
            for error in (TimeoutError("private"), None):
                session.call_tool.reset_mock()
                session.call_tool.side_effect = error
                session.call_tool.return_value.model_dump.return_value = {"isError": True}
                with self.assertRaisesRegex(RuntimeError, "verify local MCP profile") as ctx:
                    asyncio.run(local_first.execute("runFlash", {"pressure": 40}))
                self.assertNotIn("private", str(ctx.exception))
                session.call_tool.assert_awaited_once_with(
                    "manageIndustrialProfile", {"profileJson": {"action": "getActive"}}
                )
                session.list_tools.assert_not_awaited()
                direct.assert_not_called()

    def test_session_uses_only_stdio(self):
        import mcp_stdio

        jar = Path("runner with spaces.jar")
        with patch.dict(os.environ, {"JAVA_TOOL_OPTIONS": "-Xmx512m"}):
            session = mcp_stdio.start("java", jar=jar)
        self.assertEqual(session.command[-2:], ["-jar", str(jar)])
        self.assertIn("-Dquarkus.http.host-enabled=false", session.command)
        self.assertIn("-Dquarkus.profile=stdio", session.command)
        self.assertIn("-Xmx512m", session.env["JAVA_TOOL_OPTIONS"])

    def test_hosted_secrets_stay_out_of_local_server(self):
        with patch.dict(
            "os.environ", {"NEQSIM_HOSTED_TOKEN": "dummy", "NEQSIM_OFFLINE": "1"}
        ):
            env = java_environment()
            self.assertNotIn("NEQSIM_HOSTED_TOKEN", env)
            self.assertEqual(env["NEQSIM_OFFLINE"], "1")

    def test_sdk_repeated_cursor_stops_discovery(self):
        page = SimpleNamespace(tools=[], nextCursor="repeat")
        listing = AsyncMock(side_effect=[page, page])
        with self.assertRaisesRegex(RuntimeError, "Repeated MCP"):
            asyncio.run(available_tools(SimpleNamespace(list_tools=listing)))

    def test_no_direct_retry_after_restriction_or_invocation(self):
        with (
            patch("mcp_session.sdk_supported", return_value=False),
            patch("mcp_stdio.shutil.which", return_value="java"),
            patch("mcp_stdio.start") as start,
            patch.object(local_first, "direct_lab") as fallback,
        ):
            session = start.return_value.__enter__.return_value
            session.tools.return_value = {}
            with self.assertRaisesRegex(RuntimeError, "restricted"):
                asyncio.run(local_first.execute("runFlash", {}))
            session.request.assert_not_called()
            session.tools.return_value = {
                "runFlash": {
                    "inputSchema": {"properties": {"pressure": {"type": "number"}}}
                }
            }
            session.request.return_value = {"isError": True}
            self.assertTrue(asyncio.run(local_first.execute("runFlash", {}))["failed"])
            start.return_value.__exit__.side_effect = TimeoutError("cleanup")
            with self.assertRaisesRegex(TimeoutError, "cleanup"):
                asyncio.run(local_first.execute("runFlash", {}))
            self.assertEqual(session.request.call_count, 2)
            fallback.assert_not_called()

    def test_teardown_cannot_turn_a_restriction_into_fallback(self):
        fixture = (
            Path(local_first.__file__).resolve().parents[1]
            / "references/methane-water.json"
        )
        case = json.loads(fixture.read_bytes())
        with (
            patch("mcp_session.sdk_supported") as sdk,
            patch("mcp_session.open_session") as start,
            patch("mcp_session.available_tools", return_value={}),
            patch("mcp_stdio.shutil.which", return_value="java"),
            patch("mcp_stdio.start") as bundled,
            patch.object(local_first, "direct_lab") as fallback,
        ):
            bundled.return_value.__enter__.return_value.tools.return_value = {}
            bundled.return_value.__exit__.side_effect = TimeoutError("cleanup")
            start.return_value.__aexit__.side_effect = TimeoutError("cleanup")
            for enabled in (True, False):
                sdk.return_value = enabled
                with self.assertRaisesRegex(TimeoutError, "cleanup"):
                    asyncio.run(local_first.execute("runFlash", case))
            fallback.assert_not_called()

    def test_untested_sdk_major_uses_bundled_client(self):
        # A host-preinstalled mcp 2.x broke open_session; it must not be selected.
        import mcp_session

        for installed, expected in (("1.29.0", True), ("1.30.1", True), ("2.3.0", False)):
            with patch("importlib.metadata.version", return_value=installed):
                self.assertEqual(mcp_session.sdk_supported(), expected)
        with (
            patch("mcp_session.sdk_supported", return_value=False),
            patch("mcp_session.open_session") as sdk,
            patch("mcp_stdio.call", return_value={"isError": False, "content": []}),
        ):
            result = asyncio.run(local_first.execute("runFlash", {}))
            self.assertEqual(result["route"], "local-stdio")
            sdk.assert_not_called()
        with patch("mcp_session.sdk_supported", return_value=False):
            with self.assertRaisesRegex(ImportError, "mcp_stdio.py"):
                asyncio.run(mcp_session.open_session().__aenter__())

    def test_entry_scripts_run_with_safe_path(self):
        # PYTHONSAFEPATH=1 removes the script directory from sys.path.
        scripts = Path(local_first.__file__).resolve().parent
        env = {**os.environ, "PYTHONSAFEPATH": "1"}
        env.pop("PYTHONPATH", None)
        for script in ("mcp_stdio.py", "local_first.py", "orchestrate.py", "water_lab.py"):
            with self.subTest(script=script):
                done = subprocess.run(
                    [sys.executable, str(scripts / script), "--help"],
                    env=env,
                    capture_output=True,
                    text=True,
                    cwd=Path(__file__).resolve().parent,
                )
                self.assertEqual(done.returncode, 0, done.stderr)

    def test_host_without_java_gets_one_actionable_line(self):
        # A chat host may have Python but no Java and no NeqSim wheel. Each entry
        # point must name what is missing and never print a traceback.
        from tempfile import TemporaryDirectory

        scripts = Path(local_first.__file__).resolve().parent
        fixture = (scripts.parent / "references/methane-water.json").read_text()
        other = json.dumps(
            {
                **json.loads(fixture),
                "components": {"methane": 0.8, "ethane": 0.2},
                "eos": "SRK",
            }
        )
        with TemporaryDirectory() as empty:
            env = {**os.environ, "PATH": empty, "NEQSIM_MCP_CACHE": empty}
            for name in ("NEQSIM_MCP_JAR", "NEQSIM_OFFLINE", "NEQSIM_REQUIRE_MCP"):
                env.pop(name, None)

            def run(script, *args, data=None):
                # -S hides site-packages, so the wheel is absent as well.
                return subprocess.run(
                    [sys.executable, "-I", "-S", str(scripts / script), *args],
                    input=data,
                    env=env,
                    capture_output=True,
                    text=True,
                )

            ran = "No calculation was run"
            for args, data, code, expected in (
                (["runFlash"], fixture, 1, ["pip install neqsim==", ran]),
                (["runFlash"], other, 2, ["public CPA lab", "gave no result"]),
                (["runProcess"], '{"processJson":{}}', 1, [ran]),
            ):
                with self.subTest(args=args, data=data[:40]):
                    done = run("local_first.py", *args, data=data)
                    self.assertEqual(done.returncode, code, done.stderr)
                    self.assertFalse(done.stdout)
                    self.assertNotIn("Traceback", done.stderr)
                    for text in [
                        *expected,
                        "Java 21+ not found",
                        "Nothing was sent to a remote service",
                        "--doctor",
                    ]:
                        self.assertIn(text, done.stderr)
            for script, args in (
                ("flash.py", []),
                ("orchestrate.py", ["--field", str(Path(empty) / "study")]),
            ):
                with self.subTest(script=script):
                    done = run(script, *args)
                    self.assertEqual(done.returncode, 1, done.stderr)
                    self.assertFalse(done.stdout)
                    self.assertNotIn("Traceback", done.stderr)
                    self.assertIn("pip install neqsim==", done.stderr)
            self.assertFalse((Path(empty) / "study").exists())
            done = run("mcp_stdio.py", "--doctor")
            self.assertEqual(done.returncode, 2, done.stderr)
            report = json.loads(done.stdout)
            self.assertIsNone(report["java"])
            self.assertIs(report["ready"], False)
            self.assertIsNone(report["neqsim_wheel"])
            steps = " ".join(report["next_steps"])
            for text in ("Java 21", "downloaded", "pip install neqsim=="):
                self.assertIn(text, steps)

    def test_doctor_reports_java_version_and_offline_cache(self):
        import mcp_stdio

        shown = SimpleNamespace(stderr='openjdk version "17.0.9" 2023-10-17\n', stdout="")
        with patch("mcp_stdio.subprocess.run", return_value=shown):
            self.assertEqual(mcp_stdio.java_major("java"), 17)
        shown.stderr = 'java version "1.8.0_392"\n'
        with patch("mcp_stdio.subprocess.run", return_value=shown):
            self.assertEqual(mcp_stdio.java_major("java"), 8)
        with patch("mcp_stdio.subprocess.run", side_effect=OSError):
            self.assertIsNone(mcp_stdio.java_major("java"))
        from tempfile import TemporaryDirectory

        with (
            TemporaryDirectory() as empty,
            patch.dict(os.environ, {"NEQSIM_MCP_CACHE": empty, "NEQSIM_OFFLINE": "1"}),
            patch("mcp_stdio.java_major", return_value=17),
        ):
            os.environ.pop("NEQSIM_MCP_JAR", None)
            report = mcp_stdio.doctor("java")
        self.assertIs(report["ready"], False)
        self.assertEqual(report["java_version"], 17)
        steps = " ".join(report["next_steps"])
        self.assertIn("Java 17 found", steps)
        self.assertIn("Offline mode is on", steps)

    def test_reject_ambiguous_arguments_before_any_local_route(self):
        scripts = Path(local_first.__file__).resolve().parent
        fixture = (scripts.parent / "references/methane-water.json").read_text()
        repeated = '{"methane":0.9,"water":0.1,"methane":0.7,"water":0.3}'
        bad_feed = json.dumps({**json.loads(fixture), "components": repeated})
        # No SDK, Java, cached runner or credentials should be needed to diagnose
        # a malformed request. A bad second case must not execute the first.
        for script, option in (
            ("local_first.py", []),
            ("mcp_session.py", ["--call"]),
            ("mcp_stdio.py", ["--call"]),
            ("mcp_stdio.py", ["--batch"]),
        ):
            for raw, message in (
                ('{"eos":"CPA","eos":"PR"}', "Duplicate JSON field"),
                (
                    '{"pressureUnit":"bara","pressureUnit":"barg"}',
                    "Duplicate JSON field",
                ),
                ('{"components":' + repeated + "}", "Duplicate JSON field"),
                (bad_feed, "Duplicate JSON field"),
                ('{"temperature":1e999}', "Nonfinite JSON constant"),
                ('{"pressure":NaN}', "Nonfinite JSON constant"),
                (
                    json.dumps({"components": '{"methane":-1e999}'}),
                    "Nonfinite JSON constant",
                ),
                ('{"components":"[]"}', "Expected a JSON object"),
                ('{"components":{"methane":0.9,"water":0.01}}', "sum to 1"),
                (json.dumps({"components": '{"methane":90,"water":10}'}), "numeric mole fractions"),
            ):
                with self.subTest(script=script, option=option, raw=raw):
                    data = f"[{fixture},{raw}]" if option == ["--batch"] else raw
                    done = subprocess.run(
                        [
                            sys.executable,
                            "-I",
                            "-S",
                            scripts / script,
                            *option,
                            "runFlash",
                        ],
                        input=data,
                        text=True,
                        capture_output=True,
                        env={**os.environ, "PATH": "", "NEQSIM_OFFLINE": "1"},
                    )
                    self.assertNotEqual(done.returncode, 0)
                    self.assertFalse(done.stdout)
                    self.assertIn(message, done.stderr)
                    self.assertNotIn("Traceback", done.stderr)

    def test_embedded_composition_checked_before_sdk_or_fallback(self):
        from mcp_stdio import call

        bad = {"components": '{"water":0.1,"water":0.3}'}
        with (
            patch("mcp_session.sdk_supported") as sdk,
            patch("mcp_stdio.start") as start,
            patch.object(local_first, "direct_lab") as fallback,
        ):
            with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
                asyncio.run(local_first.execute("runFlash", bad))
            with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
                call("runFlash", bad)
            sdk.assert_not_called()
            start.assert_not_called()
            fallback.assert_not_called()

    def test_flash_input_preserves_both_wire_forms(self):
        import io
        from mcp_session import read_arguments

        feed = {"methane": 0.9, "water": 0.1}
        cases = [
            {"components": feed, "pressure": 40.0, "eos": "CPA"},
            {"components": json.dumps(feed), "pressure": 40.0, "eos": "PR"},
        ]
        with patch("sys.stdin", io.StringIO(json.dumps(cases))):
            self.assertEqual(read_arguments("runFlash", batch=True), cases)
        # This field in unrelated tools need not be a flash composition.
        with patch("sys.stdin", io.StringIO('{"components":"methane,water"}')):
            self.assertEqual(read_arguments("other"), {"components": "methane,water"})
        with patch("sys.stdin", io.StringIO("[]")):
            with self.assertRaisesRegex(ValueError, "nonempty"):
                read_arguments("runFlash", batch=True)
        # A file works in shells without input redirection. PowerShell may
        # write a byte order mark. Empty input must say what to send.
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as folder:
            saved = Path(folder) / "cases.json"
            saved.write_text(json.dumps(cases), encoding="utf-8-sig")
            self.assertEqual(
                read_arguments("runFlash", batch=True, source=saved), cases
            )
            scripts = Path(local_first.__file__).resolve().parent
            fixture = scripts.parent / "references/methane-water.json"
            for script, args in (
                ("local_first.py", ["runFlash"]),
                ("mcp_stdio.py", ["--call", "runFlash"]),
            ):
                with self.subTest(script=script):
                    done = subprocess.run(
                        [sys.executable, "-I", "-S", str(scripts / script), *args,
                         "--input", str(Path(folder) / "missing.json")],
                        capture_output=True, text=True, stdin=subprocess.DEVNULL,
                    )
                    self.assertNotEqual(done.returncode, 0)
                    self.assertFalse(done.stdout)
                    self.assertNotIn("Traceback", done.stderr)
                    self.assertIn("missing.json", done.stderr)
            self.assertTrue(fixture.is_file())
        for empty in ("", " \n", "\ufeff"):
            with patch("sys.stdin", io.StringIO(empty)):
                with self.assertRaisesRegex(ValueError, "--input FILE"):
                    read_arguments("runFlash")

    def test_batch_reuses_one_server(self):
        import io
        import mcp_stdio

        cases = [{"pressure": 200.0}, {"pressure": 250.0}]
        with (
            patch("mcp_stdio.shutil.which", return_value="java"),
            patch("mcp_stdio.start") as start,
            patch("sys.argv", ["mcp_stdio.py", "--batch", "runFlash"]),
            patch("sys.stdin", io.StringIO(json.dumps(cases))),
            patch("sys.stdout", new_callable=io.StringIO) as out,
        ):
            session = start.return_value.__enter__.return_value
            session.tools.return_value = {
                "runFlash": {
                    "inputSchema": {"properties": {"pressure": {"type": "number"}}}
                }
            }
            session.request.side_effect = [
                {"isError": False, "content": []},
                {"structuredContent": {"converged": False}},
            ]
            self.assertEqual(mcp_stdio.main(), 1)
            self.assertEqual(start.call_count, 1)
            self.assertEqual(len(out.getvalue().splitlines()), 2)
            sent = [c.args[1]["arguments"] for c in session.request.call_args_list]
            self.assertEqual(sent, cases)

    def test_ambiguous_tool_text_fails_in_both_clients(self):
        for text, failed in (
            ('{"status":"failed","status":"success"}', True),
            ('{"provenance":{"converged":false,"converged":true}}', True),
            ('{"status":"success","value":NaN}', True),
            ('{"status":"success","value":1e999}', True),
            ("Ordinary text", False),
        ):
            with self.subTest(text=text):
                item = dict(type="text", text=text)
                sdk = SimpleNamespace(isError=False, content=[SimpleNamespace(**item)])
                self.assertEqual(response_failed(sdk), failed)
                self.assertEqual(engineering_failed({"content": [item]}), failed)

    def test_duplicate_envelope_is_not_retried_or_ignored(self):
        from mcp_stdio import StdioSession

        server = (
            "import sys; sys.stdin.readline(); "
            """print('{"id":1,"result":{},"result":{}}', flush=True)"""
        )
        with self.assertRaisesRegex(RuntimeError, "Invalid MCP JSON"):
            with StdioSession([sys.executable, "-c", server], timeout=5):
                self.fail("Accepted duplicate result")

    def test_envelopes(self):
        for payload in (
            {"status": "blocked"},
            {"converged": False},
            {"success": False},
            {"status": "approval_required"},
            {"status": "success", "provenance": {"converged": False}},
            {"status": "success", "qualityGate": {"verdict": "FAILED"}},
        ):
            with self.subTest(payload=payload):
                self.assertTrue(engineering_failed({"structuredContent": payload}))
                self.assertTrue(
                    engineering_failed(
                        {"content": [{"type": "text", "text": json.dumps(payload)}]}
                    )
                )
                text = SimpleNamespace(type="text", text=json.dumps(payload))
                self.assertTrue(
                    response_failed(SimpleNamespace(isError=False, content=[text]))
                )
                self.assertTrue(
                    response_failed(
                        SimpleNamespace(
                            isError=False, content=[], structuredContent=payload
                        )
                    )
                )
        self.assertTrue(response_failed(SimpleNamespace(isError=True)))
        self.assertFalse(
            response_failed(
                SimpleNamespace(
                    isError=False, content=[], structuredContent={"status": "success"}
                )
            )
        )


if __name__ == "__main__":
    unittest.main()
