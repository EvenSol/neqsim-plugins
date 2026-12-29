"""Check offline behavior, MCP routing, role selection and the installed field example."""

import asyncio
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def check_reused_jvm(scripts, runner):
    # The same release number can refer to different Java artifacts. Use a
    # child JVM so a deliberately wrong classpath cannot affect later tests.
    probe = """
import sys
import jpype
sys.path.insert(0, sys.argv[1])
jpype.startJVM(classpath=[sys.argv[2]])
from flash import verified_engine
try:
    verified_engine()
except ValueError as exc:
    assert "JAR differs" in str(exc), exc
else:
    raise AssertionError("MCP runner was accepted as the Python wheel library")
"""
    subprocess.run([sys.executable, "-c", probe, scripts, runner], check=True)


def check_field_inflow(study):
    """Independent composite IPR and stock-tank mass-basis checks on shipped cases."""
    basis = study["inflow_basis"]
    assert basis["law"] == "composite linear/Vogel"
    pb = basis["bubble_point_bara"]
    pwf = basis["bottomhole_bara"]
    factor = basis["produced_mass_kg_per_stock_tank_sm3"]
    assert math.isclose(pb, 217.2027, abs_tol=0.01)
    assert pwf == 160.0 < pb
    assert basis["stock_tank_temperature_K"] == 288.15
    assert basis["stock_tank_bara"] == 1.01325
    assert math.isclose(factor, 1260.5709, abs_tol=0.1)
    assert basis["liquid_pi_sm3_day_bar"] == {"A": 15.0, "B": 12.0}
    assert [s["reservoir_bara"] for s in study["snapshots"]] == [240, 220]
    for s in study["snapshots"]:
        pr = s["reservoir_bara"]
        assert pr > pb
        for case in s["cases"]:
            for tag, pi in (("A", 15.0), ("B", 12.0)):
                stream = case["streams"][tag + " bottomhole"]
                inflow = stream["inflow"]
                x = pwf / pb
                expected = pi * (pr - pb) + pi * pb / 1.8 * (1 - 0.2 * x - 0.8 * x**2)
                assert set(inflow["bottomhole_phase_types"]) == {"GAS", "OIL"}
                # Near the bubble point the cubic EOS may label the single phase
                # GAS; do not use that label as the inflow rate basis.
                assert len(inflow["reservoir_phase_types"]) == 1
                assert math.isclose(stream["bara"], pwf, rel_tol=1e-6)
                assert math.isclose(
                    inflow["stock_tank_liquid_sm3_day"], expected, rel_tol=1e-6
                )
                assert math.isclose(
                    stream["kg_h"], expected * factor / 24, rel_tol=1e-6
                )
            assert abs(case["mass_residual_kg_h"]) < 1e-3
            assert all(abs(v) < 1e-6 for v in case["boundary_residual_mol_s"].values())
            assert abs(case["host_energy_residual_kW"]) < 1e-3


def main():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        with ZipFile(ROOT / "dist/neqsim.zip") as bundle:
            bundle.extractall(root)
        skill = root / "skills/neqsim"
        scripts = skill / "scripts"
        sys.path.insert(0, str(scripts))
        import flash as direct_api
        import replay_water
        import local_first
        import orchestrate
        import mcp_session

        flash = json.loads((skill / "references/methane-water.json").read_text())
        assert (asyncio.run(local_first.execute("runFlash", flash)))[
            "route"
        ] == "local-stdio"
        check_reused_jvm(scripts, mcp_session.resolve_jar())
        with patch.dict(
            os.environ,
            {
                "NEQSIM_OFFLINE": "1",
                "NEQSIM_MCP_CACHE": str(root / "empty"),
                "NEQSIM_MCP_JAR": "",
                "NEQSIM_REQUIRE_MCP": "0",
                "NEQSIM_HOSTED_URL": "https://unreachable.invalid/mcp",
            },
        ), patch.object(mcp_session, "urlopen") as download:
            result = asyncio.run(local_first.execute("runFlash", flash))
            assert (
                result["route"] == "local-jpype"
                and result["result"]["pressure_bara"] == 40
            )
            assert (
                result["result"]["loaded_runtime_sha256"] == direct_api.WHEEL_JAR_SHA256
            )
            # Object and string forms must select the same narrowly scoped fallback.
            equivalent = dict(flash, components={"water": 0.1, "methane": 0.9})
            same = asyncio.run(local_first.execute("runFlash", equivalent))
            assert same["route"] == "local-jpype" and same["checks"] == result["checks"]
            # A user may edit the example before sending it. That must never
            # change what the fixed lab or a replay claims to have calculated.
            example = skill / "references/methane-water.json"
            original = example.read_bytes()
            try:
                changed = dict(flash, eos="PR", pressure=55.0)
                example.write_text(json.dumps(changed))
                for operation in (
                    lambda: asyncio.run(local_first.execute("runFlash", changed)),
                    replay_water.contract,
                ):
                    try:
                        operation()
                    except ValueError as exc:
                        assert "public CPA lab" in str(exc), exc
                    else:
                        raise AssertionError(
                            "Edited example changed the public lab contract"
                        )
            finally:
                example.write_bytes(original)
            # Exercise the same cold-cache path without the Python SDK.
            with patch("importlib.util.find_spec", return_value=None):
                direct = asyncio.run(local_first.execute("runFlash", flash))
                assert direct["route"] == "local-jpype"
                assert direct["checks"] == result["checks"]
                try:
                    asyncio.run(local_first.execute("runFlash", flash, allow_lab=False))
                except RuntimeError as exc:
                    assert "No remote retry" in str(exc)
                else:
                    raise AssertionError("MCP-only execution fell back")
            download.assert_not_called()
            for tool, args in [
                ("runProcess", {}),
                ("runFlash", {**flash, "eos": "PR"}),
            ]:
                try:
                    asyncio.run(local_first.execute(tool, args))
                except (RuntimeError, ValueError):
                    continue
                raise AssertionError("A different case was silently executed")
        assert [r["id"] for r in orchestrate.plan("phase flash")] == ["pvt-agent"]
        roles = orchestrate.plan("reservoir to export pressure optimization and report")
        assert len(roles) == 5 and len(roles[-1]["requires"]) == 4
        assert all(len(s["revision"]) == 40 for r in roles for s in r["skills"])
        out = root / "study"
        subprocess.run(
            [sys.executable, scripts / "orchestrate.py", "--field", out], check=True
        )
        study = json.loads((out / "case.json").read_text())
        assert study["preflight"]["route"] == "local-stdio"
        check_field_inflow(study)
        assert [x["selected_mp_bara"] for x in study["snapshots"]] == [12, 12]
        assert (
            study["snapshots"][0]["cases"][0]["streams"]["HP feed"]["kg_h"]
            > study["snapshots"][1]["cases"][0]["streams"]["HP feed"]["kg_h"]
        )
        assert orchestrate.choose(study["snapshots"][0]["cases"], 1, 1) is None
        with (out / "streams.csv").open() as stream:
            assert len(list(csv.DictReader(stream))) == 72
        ElementTree.parse(out / "flow.svg")
        report = (out / "report.html").read_text(encoding="utf-8")
        assert report.count("<section>") == 3
        assert "composite linear/Vogel" in report
        assert "217.20 bara" in report
        assert "stock-tank oil (not oil density)" in report
        assert "Reservoir flash label(s): GAS" in report
        assert "squared-pressure productivity indices" not in report
        print("Local routing, workflow and field report checks passed")


if __name__ == "__main__":
    main()
