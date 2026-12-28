"""Case 03 client regression tests against the extracted session."""

import asyncio
import hashlib
import json
import os
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks"))
from flow import HYDRATE_FEEDS, HYDRATE_POINTS, compare_hydrates

TOOL = "runFlowAssurance"


class HydrateStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        with ZipFile(ROOT / "dist/neqsim.zip") as bundle:
            bundle.extractall(tmp.name)
        cls.scripts = Path(tmp.name) / "skills/neqsim/scripts"
        # Extracted scripts can add their own directory to sys.path and
        # cache paths to fixtures. Drop those imports before deleting the ZIP tree.
        original_path = sys.path[:]

        def unload_scripts():
            sys.path[:] = original_path
            for name, module in list(sys.modules.items()):
                source = getattr(module, "__file__", None)
                if source and Path(source).is_relative_to(cls.scripts):
                    sys.modules.pop(name, None)

        cls.addClassCleanup(unload_scripts)
        sys.path.insert(0, str(cls.scripts))

    def setUp(self):
        self.spec = dict(
            analysis="hydrateRiskMap",
            model="CPA",
            components=HYDRATE_FEEDS[1],
            profilePoints=HYDRATE_POINTS,
        )

    def test_measured_basis_and_pressure_interval(self):
        from hydrate_data import feed, score, stations

        observations = [(5 + i * 0.5, 275 + i) for i in range(5)]
        gas = feed(20, 9)
        mass = gas["MEG"] * 62.068
        self.assertAlmostEqual(mass / (mass + gas["water"] * 18.01528), 0.20)
        self.assertEqual(gas["MEG"], feed(20, 1)["MEG"])
        points = stations(observations)
        self.assertEqual([p["pressure_bara"] for p in points[:3]], [49.8, 50, 50.2])
        rows = [
            dict(
                distance_km=p["km"],
                pressure_bara=p["pressure_bara"],
                actualTemperature_C=10,
                hydrateTemperature_C=observations[i // 3][1]
                - 273.15
                + 0.15
                + (i % 3 - 1) * 0.06,
            )
            for i, p in enumerate(points)
        ]
        result = score(20, observations, rows)
        self.assertEqual(result["overlap_count"], 5)
        self.assertAlmostEqual(result["mean_absolute_error_K"], 0.15)
        for bad in (
            rows[:-1],
            rows[::-1],
            [dict(rows[0], hydrateTemperature_C=float("nan")), *rows[1:]],
        ):
            with self.assertRaises(ValueError):
                score(20, observations, bad)

    def test_paired_suppression_at_inhibited_pressures(self):
        from hydrate_data import compare_measurements

        # Synthetic series deliberately use different pressure grids. Reference
        # temperatures and suppression values are never sent to the solver.
        series = {
            0: [(5.0, 279.0, 0.0)],
            10: [(6.0, 278.0, 2.0)],
            20: [(7.0, 276.0, 5.0)],
        }
        calls = []

        async def calculate(tool, *, flowAssuranceJson):
            self.assertEqual(tool, TOOL)
            spec = json.loads(flowAssuranceJson)
            gas = spec["components"]["methane"]
            inhibited = "MEG" in spec["components"]
            points = spec["profilePoints"]
            p = points[1]["pressure_bara"]
            calls.append((gas, inhibited, p))
            self.assertEqual([q["temperature_C"] for q in points], [10] * 3)
            # Water reference is 0.2 K low. Suppression is 0.3 K high.
            drop = {60: 2.3, 70: 5.3}[p] if inhibited else 0.0
            return {
                "profile": [
                    dict(
                        q,
                        distance_km=q["km"],
                        actualTemperature_C=10,
                        hydrateTemperature_C=273.8
                        + q["pressure_bara"] / 10
                        - drop
                        - 273.15,
                    )
                    for q in points
                ]
            }

        # The public benchmark must reject an unverified series before dispatch.
        with self.assertRaisesRegex(ValueError, "transcription"):
            asyncio.run(compare_measurements(calculate, series))
        self.assertFalse(calls)
        canonical = json.dumps(series, separators=(",", ":")).encode()
        digest = hashlib.sha256(canonical).hexdigest()
        with patch("hydrate_data.PAIRED_SHA256", digest):
            result = asyncio.run(compare_measurements(calculate, series))
        self.assertEqual(result["numeric_rows_sha256"], digest)
        self.assertEqual(result["status"], "screening_only")
        self.assertEqual(len(calls), 10)
        for key, ratio in (("primary", 9), ("loading_sensitivity", 1)):
            self.assertNotIn("suppression", result[key][0]["rows"][0])
            for case, p in zip(result[key][1:], (60, 70), strict=True):
                self.assertIn((ratio, False, p), calls)
                self.assertIn((ratio, True, p), calls)
                row = case["rows"][0]
                pair = row["suppression"]
                self.assertAlmostEqual(pair["signed_error_K"], 0.3)
                self.assertAlmostEqual(pair["water_reference_error_K"], -0.2)
                self.assertAlmostEqual(row["signed_error_K"], -0.5)
                self.assertAlmostEqual(case["mean_signed_suppression_error_K"], 0.3)
                for endpoint in pair["pressure_endpoints_K"]:
                    self.assertAlmostEqual(endpoint, pair["predicted_K"])

    def test_matched_water_control_must_be_complete_and_aligned(self):
        from hydrate_data import score, stations

        observations = [(5.5, 277.0, 2.2)]
        rows = [
            {
                "pressure_bara": q["pressure_bara"],
                "distance_km": q["km"],
                "actualTemperature_C": 10,
                "hydrateTemperature_C": i + 3.0,
            }
            for i, q in enumerate(stations(observations))
        ]
        for control in (
            None,
            rows[:-1],
            rows[::-1],
            [dict(rows[0], pressure_bara=54.7), *rows[1:]],
            [dict(rows[0], hydrateTemperature_C=float("nan")), *rows[1:]],
            [dict(rows[0], hydrateTemperature_C=True), *rows[1:]],
            [dict(rows[0], hydrateTemperature_C=9), *rows[1:]],
        ):
            with self.subTest(control=control), self.assertRaises(ValueError):
                score(10, observations, rows, control)

    def test_incomplete_or_wrong_units_stop_before_startup(self):
        from hydrate_data import load_measurements

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            for header in ("pressure_bara", "pressure_MPa"):
                path.write_text(f"MEG_mass_pct,{header},temperature_K\n10,5,278\n")
                with self.assertRaises(ValueError):
                    load_measurements(path)

            path.write_text(
                "MEG_mass_pct,pressure_MPa,temperature_K,suppression_K\n10,5,278,2.2\n"
            )
            with self.assertRaisesRegex(ValueError, "transcription"):
                load_measurements(path)

    def test_specialist(self):
        from orchestrate import plan

        roles = plan("Screen and report hydrate margins with MEG")
        self.assertEqual(
            [r["id"] for r in roles], ["pvt-agent", "hydrate-screening-agent"]
        )
        self.assertEqual(roles[-1]["requires"], ["pvt-agent"])
        self.assertIn("neqsim-meg-loop", [s["id"] for s in roles[-1]["skills"]])
        combined = plan("Check hydrate and wax after process separation and optimize")
        self.assertTrue(
            {
                "flow-assurance-engineer-agent",
                "hydrate-screening-agent",
                "production-optimization-agent",
            }
            <= {r["id"] for r in combined}
        )

    def test_no_dispatch_for_ignored_settings(self):
        import local_first
        from mcp_session import validate_arguments

        for spec in (
            self.spec,
            dict(
                self.spec,
                components={"methane": 9, "water": 1, "MEG": 0, "nitrogen": 1e-8},
            ),
            {
                "analysis": "waxAppearance",
                "temperatureRange": {"startC": 1, "endC": 10},
            },
        ):
            for encoded in (spec, json.dumps(spec)):
                validate_arguments(TOOL, {"flowAssuranceJson": encoded})
        with (
            patch("mcp_session.sdk_supported") as sdk,
            patch.object(local_first, "direct_lab") as direct,
        ):
            for change in (
                {"analysisConfig": {"MEG_wt_pct": 20}},
                {"inhibitor": "MEG"},
                {"model": "CPA-SRK"},
                {"pressure_bara": 75},
                {"components": {"water": -1}},
                {"profilePoints": []},
                {"profilePoints": [dict(HYDRATE_POINTS[0], pressureUnit="barg")]},
                {"profilePoints": [dict(HYDRATE_POINTS[0], temperature_C=False)]},
                {"profilePoints": [dict(HYDRATE_POINTS[0], pressure_bara=0)]},
            ):
                spec = {**self.spec, **change}
                for encoded in (spec, json.dumps(spec)):
                    with self.subTest(change=change), self.assertRaises(ValueError):
                        asyncio.run(
                            local_first.execute(TOOL, dict(flowAssuranceJson=encoded))
                        )
            sdk.assert_not_called()
            direct.assert_not_called()

    def test_cli_rejects_second_case_before_first_call(self):
        good = dict(flowAssuranceJson=self.spec)
        bad = dict(
            flowAssuranceJson=json.dumps(
                dict(self.spec, analysisConfig={"MEG_wt_pct": 20})
            )
        )
        r = subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                self.scripts / "mcp_stdio.py",
                "--batch",
                TOOL,
            ],
            input=json.dumps([good, bad]),
            text=True,
            capture_output=True,
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(r.stdout)
        self.assertIn("Invalid case 2", r.stderr)
        self.assertIn("analysisConfig", r.stderr)

    def profile_reply(self):
        rows = [
            dict(
                distance_km=p["km"],
                pressure_bara=p["pressure_bara"],
                actualTemperature_C=p["temperature_C"],
                hydrateTemperature_C=11,
                subcooling_C=p["temperature_C"] - 11,
                riskLevel="CRITICAL",
            )
            for p in HYDRATE_POINTS
        ]
        return dict(
            tool=TOOL,
            analysis="hydrateRiskMap",
            status="success",
            qualityGate={"verdict": "passed", "engineeringReviewRequired": True},
            provenance={
                "engine": "NeqSim",
                "resultOrigin": "direct_computation",
                "convergence": {"converged": True},
                "converged": True,
                "model": "CPAs-SRK-EOS-statoil",
                "thermodynamicModel": "CPAs-SRK-EOS-statoil",
                "mixingRule": "10",
            },
            warnings=["review"],
            data=dict(
                model="CPAs-SRK-EOS-statoil",
                mixingRule=10,
                mixingRuleName="CLASSIC_TX_CPA",
                feed={"basis": "mole_fraction", "components": dict(HYDRATE_FEEDS[1])},
                totalPoints=3,
                unknownPointCount=0,
                profile=rows,
                criticalPointCount=3,
                overallRisk="CRITICAL",
                minimumSubcooling_C=-4,
            ),
        )

    def test_electrolyte_model_identity_and_feed(self):
        from mcp_session import payloads_failed, validate_arguments

        feed = {"methane": 0.6, "water": 0.4, "Na+": 0.02, "Cl-": 0.02}
        spec = dict(self.spec, model="ECPA", components=feed)
        validate_arguments(TOOL, {"flowAssuranceJson": spec})
        reply = self.profile_reply()
        model = "Electrolyte-CPA-EOS-statoil"
        reply["data"]["model"] = model
        reply["provenance"].update(model=model, thermodynamicModel=model)
        reply["data"]["feed"]["components"] = {
            key: value / sum(feed.values()) for key, value in feed.items()
        }
        self.assertFalse(payloads_failed([reply], hydrate=spec))
        rule_spec = dict(spec, mixingRule="10")
        validate_arguments(TOOL, {"flowAssuranceJson": rule_spec})
        self.assertFalse(payloads_failed([reply], hydrate=rule_spec))
        with self.assertRaises(ValueError):
            validate_arguments(
                TOOL, {"flowAssuranceJson": dict(spec, mixingRule="CLASSIC")}
            )
        for bad in (
            dict(reply, status="error"),
            dict(reply, data=dict(reply["data"], model="CPAs-SRK-EOS-statoil")),
            dict(reply, data=dict(reply["data"], mixingRule=2)),
        ):
            self.assertTrue(payloads_failed([bad], hydrate=spec))
        bad = deepcopy(reply)
        del bad["data"]["feed"]["components"]["Cl-"]
        self.assertTrue(payloads_failed([bad], hydrate=spec))
        for bad_feed in (dict(feed, NaCl=0.01), dict(feed, MEG=0)):
            with self.assertRaises(ValueError):
                validate_arguments(
                    TOOL, {"flowAssuranceJson": dict(spec, components=bad_feed)}
                )

    def test_saline_cpa_requires_named_warning(self):
        from mcp_session import payloads_failed

        for salt in ({"Na+": 0.02, "Cl-": 0.02}, {"NaCl": 0.02}):
            feed = {"methane": 0.6, "water": 0.4, **salt}
            spec = dict(self.spec, components=feed)
            reply = self.profile_reply()
            reply["data"]["feed"]["components"] = {
                key: value / sum(feed.values()) for key, value in feed.items()
            }
            self.assertTrue(payloads_failed([reply], hydrate=spec))
            reply["qualityGate"]["verdict"] = "warning"
            self.assertTrue(payloads_failed([reply], hydrate=spec))
            reply["warnings"] = [
                "Salt species " + ", ".join(salt) + "; use ECPA with ions"
            ]
            self.assertFalse(payloads_failed([reply], hydrate=spec))

    def test_transfer_fails_closed(self):
        import hydrate_transfer as transfer

        raw = json.dumps({"flowAssuranceJson": json.dumps(self.spec)}).encode()
        with (
            TemporaryDirectory() as tmp,
            patch("hydrate_transfer.stdio.start") as start,
            patch("hydrate_transfer.resolve_jar"),
            patch("hydrate_transfer.verified", return_value=False) as verified,
            patch("hydrate_transfer.shutil.which", return_value="java"),
        ):
            path = Path(tmp) / "map.json"
            with self.assertRaisesRegex(ValueError, "pinned"):
                transfer.transfer(raw, path, "capture")
            start.assert_not_called()
            verified.return_value = True
            session = start.return_value.__enter__.return_value
            session.tools.return_value = {
                TOOL: {
                    "inputSchema": {
                        "properties": {
                            "flowAssuranceJson": {"type": ["object", "string"]}
                        }
                    }
                }
            }
            session.request.return_value = {"isError": True}
            with self.assertRaisesRegex(ValueError, "failed hydrate"):
                transfer.transfer(raw, path, "capture")
            session.request.assert_called_once()
            self.assertFalse(path.exists())
            session.request.reset_mock()
            session.request.side_effect = TimeoutError("lost reply")
            with self.assertRaisesRegex(RuntimeError, "Do not retry"):
                transfer.transfer(raw, path, "capture")
            session.request.assert_called_once()
            self.assertFalse(path.exists())
            path.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):
                transfer.transfer(raw, path, "capture")
            self.assertEqual(path.read_bytes(), b"keep")
            session.request.assert_called_once()

    def test_trial_preflight_before_any_execution(self):
        import hydrate_transfer as transfer

        raw = json.dumps({"flowAssuranceJson": self.spec}).encode()
        digest = hashlib.sha256(raw).hexdigest()
        with TemporaryDirectory() as tmp, patch.object(transfer, "execute") as execute:
            result = Path(tmp) / "result.json"
            for trial, expected in (
                ("a" * 32, None),
                (None, digest),
                ("bad", digest),
                ("a" * 32, "0" * 64),
                ("a" * 32, ""),
            ):
                with self.subTest(trial=trial, expected=expected):
                    with self.assertRaises(ValueError):
                        transfer.transfer(
                            raw, result, "capture", trial=trial, request_sha256=expected
                        )
                    execute.assert_not_called()
                    self.assertFalse(result.exists())

    def test_hydrate_transfer_from_extracted_package(self):
        # The same coordinates produce different results with and without MEG.
        # Use the real pinned Java tool for capture and for each explicit replay.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            request = folder / "input.json"
            result = folder / "result.json"

            def run(
                action, path=None, sha=None, *, proof=(), offline=False, error=None
            ):
                cmd = [
                    sys.executable,
                    "-BIS",
                    self.scripts / "hydrate_transfer.py",
                    "--request",
                    request,
                    action,
                ]
                if path is not None:
                    cmd.append(path)
                cmd.extend(proof)
                if sha is not None:
                    cmd.extend(["--sha256", sha])
                env = dict(os.environ)
                if offline:
                    env.update(PATH="", NEQSIM_MCP_JAR="must-not-start.jar")
                r = subprocess.run(
                    cmd, text=True, capture_output=True, env=env, timeout=120
                )
                if error:
                    self.assertNotEqual(r.returncode, 0)
                    self.assertFalse(r.stdout)
                    self.assertIn(error, r.stderr)
                    self.assertNotIn("Traceback", r.stderr)
                    return
                self.assertEqual(r.returncode, 0, r.stderr)
                return json.loads(r.stdout)

            def write_request(spec):
                request.write_bytes(json.dumps({"flowAssuranceJson": spec}).encode())

            write_request(self.spec)
            receipt = run("--capture", result)
            digest = receipt["artifact_sha256"]
            self.assertEqual(digest, hashlib.sha256(result.read_bytes()).hexdigest())
            self.assertEqual(
                receipt["request_sha256"],
                hashlib.sha256(request.read_bytes()).hexdigest(),
            )
            self.assertTrue(receipt["engineeringReviewRequired"])
            self.assertEqual(run("--replay", result, digest)["operation"], "replayed")
            run("--replay", result, "0" * 64, offline=True, error="SHA-256")
            # Identical inputs and an old file's matching digest are not
            # evidence for a second client. Only the evaluator supplies IDs.
            first = run("--new-trial", offline=True)
            second = run("--new-trial", offline=True)
            self.assertFalse(first["executed"])
            self.assertNotEqual(first["trial"], second["trial"])
            self.assertEqual(first["request_sha256"], receipt["request_sha256"])
            self.assertFalse(receipt["trial_checked"])
            proof = [
                "--trial",
                first["trial"],
                "--request-sha256",
                first["request_sha256"],
            ]
            wrong = [*proof]
            wrong[1] = second["trial"]
            tagged = folder / "trial.json"
            request.write_bytes(request.read_bytes() + b" ")
            run("--capture", tagged, proof=proof, offline=True, error="request SHA-256")
            self.assertFalse(tagged.exists())
            write_request(self.spec)
            issued = run("--capture", tagged, proof=proof)
            trial_hash = issued["artifact_sha256"]
            self.assertEqual(issued["trial"], first["trial"])
            self.assertFalse(issued["trial_checked"])
            for mode in ("--check", "--replay"):
                for name, sha, args in (
                    (result, digest, proof),
                    (tagged, trial_hash, ()),
                    (tagged, trial_hash, wrong),
                ):
                    run(mode, name, sha, proof=args, offline=True, error="differ")
                verified = run(
                    mode, tagged, trial_hash, proof=proof, offline=mode == "--check"
                )
                self.assertTrue(verified["trial_checked"])
                self.assertEqual(verified["trial"], first["trial"])
                self.assertEqual(verified["executed"], mode == "--replay")
                self.assertTrue(verified["engineeringReviewRequired"])
            run("--new-trial", proof=proof, offline=True, error="--new-trial")

            original = json.loads(result.read_bytes())
            # A fresh digest cannot turn a failed inner solve into evidence.
            failed = deepcopy(original)
            failed["result"]["provenance"]["convergence"]["converged"] = False
            raw = json.dumps(failed).encode()
            path = folder / "failed.json"
            path.write_bytes(raw)
            for mode in ("--check", "--replay"):
                run(
                    mode,
                    path,
                    hashlib.sha256(raw).hexdigest(),
                    offline=True,
                    error="failed hydrate response",
                )
            for field in ("runner_sha256", "plugin_version", "source_revisions"):
                changed = deepcopy(original)
                changed["identity"][field] = "invalid"
                raw = json.dumps(changed).encode()
                path = folder / "changed.json"
                path.write_bytes(raw)
                run(
                    "--replay",
                    path,
                    hashlib.sha256(raw).hexdigest(),
                    offline=True,
                    error="differ",
                )
            for change in (
                {"model": "SRK"},
                {"mixingRule": "CLASSIC"},
                {"components": HYDRATE_FEEDS[0]},
            ):
                write_request({**self.spec, **change})
                run("--replay", result, digest, offline=True, error="differ")

            untreated = folder / "untreated.json"
            run("--capture", untreated)
            write_request(self.spec)
            # Negative control: simulate a mislabeled sender, even supplying
            # a fresh checksum. Structural integrity cannot prove execution.
            swapped = folder / "swapped.json"
            treated = original["result"]
            original["result"] = json.loads(untreated.read_bytes())["result"]
            swapped.write_bytes(json.dumps(original).encode())
            new_digest = hashlib.sha256(swapped.read_bytes()).hexdigest()
            for mode in ("--check", "--replay"):
                run(mode, swapped, new_digest, offline=True, error="failed hydrate")

            # A dishonest label can still agree with every requested input.
            # Only a new solve can test the actual equilibrium temperatures.
            original["result"]["data"]["feed"] = treated["data"]["feed"]
            swapped.write_bytes(json.dumps(original).encode())
            new_digest = hashlib.sha256(swapped.read_bytes()).hexdigest()
            check = run("--check", swapped, new_digest, offline=True)
            self.assertEqual(check["operation"], "transfer_checked")
            self.assertFalse(check["executed"])
            run("--replay", swapped, new_digest, error="replay mismatch")

    def test_station_and_summary_integrity(self):
        from mcp_session import response_context, response_failed
        from mcp_stdio import engineering_failed

        def check(failed, reply, spec=self.spec):
            for encoded in (spec, json.dumps(spec)):
                ctx = response_context(TOOL, {"flowAssuranceJson": encoded})
                sdk = SimpleNamespace(
                    isError=False, structuredContent=reply, content=[]
                )
                raw = {"content": [{"type": "text", "text": json.dumps(reply)}]}
                self.assertEqual(response_failed(sdk, **ctx), failed)
                self.assertEqual(engineering_failed(raw, **ctx), failed)

        valid = self.profile_reply()
        check(False, valid)
        check(
            False,
            dict(
                valid,
                qualityGate={"verdict": "warning", "engineeringReviewRequired": True},
            ),
        )
        for key, value in (
            ("model", "SRK-EOS"),
            ("mixingRule", 2),
            ("mixingRuleName", "CLASSIC"),
            ("feed", None),
            ("feed", {"basis": "mass_fraction", "components": HYDRATE_FEEDS[1]}),
            ("feed", {"basis": "mole_fraction", "components": HYDRATE_FEEDS[0]}),
        ):
            with self.subTest(field=key):
                check(True, dict(valid, data={**valid["data"], key: value}))
        for key in ("model", "thermodynamicModel", "mixingRule"):
            provenance = {**valid["provenance"], key: "wrong"}
            check(True, dict(valid, provenance=provenance))

        for key, value in (
            ("engine", "other"),
            ("resultOrigin", "cached"),
            ("convergence", {"converged": False}),
            ("convergence", {"converged": 1}),
            ("convergence", None),
        ):
            with self.subTest(field=key, value=value):
                check(True, dict(valid, provenance={**valid["provenance"], key: value}))

        # A consistent response for another model or rule is still the wrong case.
        check(True, valid, dict(self.spec, model="PR"))
        check(True, valid, dict(self.spec, mixingRule="CLASSIC"))
        check(False, valid, dict(self.spec, model="cpa", mixingRule=" classic_tx_cpa "))
        check(
            False, valid, dict(self.spec, components={"C1": 891, "H2O": 99, "MEG": 10})
        )

        # An explicit rule takes precedence over the model default.
        explicit = deepcopy(valid)
        explicit["data"].update(mixingRule=2, mixingRuleName="CLASSIC")
        explicit["provenance"]["mixingRule"] = "2"
        check(False, explicit, dict(self.spec, mixingRule="classic"))
        check(True, explicit)
        default = {k: v for k, v in self.spec.items() if k != "model"}
        explicit["data"]["model"] = "SRK-EOS"
        explicit["provenance"].update(model="SRK-EOS", thermodynamicModel="SRK-EOS")
        check(False, explicit, default)
        check(True, explicit)
        check(
            True,
            valid,
            dict(self.spec, components={"C1": 891, "methane": 99, "MEG": 10}),
        )

        # No absolute cutoff may conceal a trace inhibitor or a dropped zero.
        trace = deepcopy(valid)
        amounts = {"methane": 9, "water": 1, "MEG": 1e-15, "nitrogen": 0}
        spec = dict(self.spec, components=amounts)
        fractions = {"methane": 0.9, "water": 0.1, "MEG": 1e-16, "nitrogen": 0.0}
        trace["data"]["feed"]["components"] = fractions
        check(False, trace, spec)
        for value in (0, True, "1e-16", -1e-16, 2e-16):
            fractions["MEG"] = value
            check(True, trace, spec)
        fractions["MEG"] = 1e-16
        del fractions["nitrogen"]
        check(True, trace, spec)

        # A self-consistent two-row response still omits the middle station.
        short = deepcopy(valid)
        del short["data"]["profile"][1]
        short["data"].update(totalPoints=2, criticalPointCount=2)
        check(True, short)
        check(True, dict(valid, analysis="waxAppearance"))
        check(True, dict(valid, provenance={}))
        check(True, dict(valid, validation={"valid": False}))
        check(True, dict(valid, autoValidation={"passed": False, "errors": 1}))
        check(True, dict(valid, autoValidation={"passed": True, "errors": 1}))
        check(
            True,
            dict(
                valid,
                qualityGate={"verdict": "passed", "engineeringReviewRequired": False},
            ),
        )
        for field, value in (
            ("minimumSubcooling_C", 4),
            ("criticalPointCount", 2),
            ("overallRisk", "LOW"),
            ("profile", list(reversed(valid["data"]["profile"]))),
        ):
            with self.subTest(field=field):
                check(True, dict(valid, data={**valid["data"], field: value}))
        for field, value in (
            ("distance_km", 0),
            ("pressure_bara", 75),
            ("actualTemperature_C", 9),
            ("subcooling_C", 3),
        ):
            changed = deepcopy(valid)
            changed["data"]["profile"][1][field] = value
            with self.subTest(field=field):
                check(True, changed)

        single = {k: v for k, v in self.spec.items() if k != "profilePoints"}
        single.update(pressure_bara=75, temperature_C=10)
        valid["data"].update(
            totalPoints=1, criticalPointCount=1, minimumSubcooling_C=-1
        )
        del valid["data"]["profile"][1:]
        check(False, valid, single)
        valid["data"]["profile"][0]["distance_km"] = 1
        check(True, valid, single)

    def test_router_preserves_failed_handoff_without_retry(self):
        import local_first

        spec = {"flowAssuranceJson": json.dumps(self.spec)}
        valid = self.profile_reply()
        conflict = dict(valid, warnings=[])
        untreated = deepcopy(valid)
        untreated["data"]["feed"]["components"] = HYDRATE_FEEDS[0]
        for reply in (
            {"content": []},
            {"structuredContent": untreated},
            {
                "content": [{"type": "text", "text": json.dumps(conflict)}],
                "structuredContent": valid,
            },
        ):
            with (
                patch("mcp_session.sdk_supported", return_value=False),
                patch("mcp_stdio.call", return_value=reply) as dispatch,
                patch.object(local_first, "direct_lab") as direct,
            ):
                result = asyncio.run(local_first.execute(TOOL, spec))
                self.assertTrue(result["failed"])
                self.assertEqual(result["response"], reply)
                dispatch.assert_called_once()
                direct.assert_not_called()

    def test_partial_profile_must_fail_even_with_passing_gate(self):
        from mcp_session import response_failed
        from mcp_stdio import engineering_failed

        point = dict(
            distance_km=0,
            pressure_bara=75,
            actualTemperature_C=10,
            hydrateTemperature_C=11,
            subcooling_C=-1,
            riskLevel="CRITICAL",
        )
        data = dict(
            totalPoints=2,
            unknownPointCount=0,
            profile=[point, dict(point, distance_km=1)],
        )

        def check(failed, **changes):
            payload = dict(
                tool=TOOL,
                analysis="hydrateRiskMap",
                status="success",
                qualityGate={"verdict": "passed"},
                data={**data, **changes},
            )
            self.assertEqual(
                failed,
                response_failed(
                    SimpleNamespace(
                        isError=False, structuredContent=payload, content=[]
                    )
                ),
            )
            self.assertEqual(
                failed,
                engineering_failed(
                    {"content": [{"type": "text", "text": json.dumps(payload)}]}
                ),
            )

        check(False)
        check(True, unknownPointCount=1)
        check(True, totalPoints=3)
        for change in (
            {"riskLevel": "UNKNOWN"},
            {"hydrateTemperature_C": None},
            {"pressure_bara": "NaN"},
        ):
            check(True, profile=[point, dict(point, **change)])

    def test_comparison_requires_coordinates_and_signed_margin(self):
        ref = {}
        profiles = []
        for feed, temp in zip(HYDRATE_FEEDS, (11, 2)):
            rows = []
            for pt in HYDRATE_POINTS:
                ref[feed.get("MEG", 0), pt["pressure_bara"]] = temp
                rows.append(
                    dict(
                        distance_km=pt["km"],
                        pressure_bara=pt["pressure_bara"],
                        actualTemperature_C=pt["temperature_C"],
                        hydrateTemperature_C=temp,
                        subcooling_C=pt["temperature_C"] - temp,
                    )
                )
            profiles.append(
                dict(
                    profile=rows,
                    totalPoints=3,
                    unknownPointCount=0,
                    minimumSubcooling_C=7 - temp,
                )
            )
        self.assertEqual(compare_hydrates(profiles, ref)["depression_K"], [9] * 3)
        for key, val in (
            ("distance_km", 3),
            ("pressure_bara", 7.5),
            ("subcooling_C", 1),
            ("hydrateTemperature_C", 11.1),
        ):
            changed = deepcopy(profiles)
            changed[0]["profile"][0][key] = val
            with self.assertRaises(ValueError):
                compare_hydrates(changed, ref)


if __name__ == "__main__":
    unittest.main()
