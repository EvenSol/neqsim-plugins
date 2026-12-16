"""Case 03 client regression tests against the extracted session."""

import asyncio
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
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
        sys.path.insert(0, str(cls.scripts))
        cls.addClassCleanup(sys.path.remove, str(cls.scripts))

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

    def test_incomplete_or_wrong_units_stop_before_startup(self):
        from hydrate_data import load_measurements

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.csv"
            for header in ("pressure_bara", "pressure_MPa"):
                path.write_text(f"MEG_mass_pct,{header},temperature_K\n10,5,278\n")
                with self.assertRaises(ValueError):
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
        with patch("mcp_session.sdk_supported") as sdk, patch.object(
            local_first, "direct_lab"
        ) as direct:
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
            provenance={"converged": True},
            warnings=["review"],
            data=dict(
                totalPoints=3,
                unknownPointCount=0,
                profile=rows,
                criticalPointCount=3,
                overallRisk="CRITICAL",
                minimumSubcooling_C=-4,
            ),
        )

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
        # A self-consistent two-row response still omits the middle station.
        short = deepcopy(valid)
        del short["data"]["profile"][1]
        short["data"].update(totalPoints=2, criticalPointCount=2)
        check(True, short)
        check(True, dict(valid, analysis="waxAppearance"))
        check(True, dict(valid, provenance={}))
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
        for reply in (
            {"content": []},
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
