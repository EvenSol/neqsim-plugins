"""Verify the installable ZIP, upstream PVT composition check and Python/Java parity."""

import json
import math
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from fluid_quality_check import FluidQualityChecker

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.check_output(args, text=True)


def main():
    with (
        TemporaryDirectory() as tmp,
        ZipFile(ROOT / "dist/neqsim-session.zip") as archive,
    ):
        archive.extractall(tmp)
        scripts = Path(tmp) / "skills/neqsim-session/scripts"
        result = json.loads(run(sys.executable, scripts / "flash.py"))
        example = scripts.parent / "references/methane-water.json"
        with example.open() as args:
            response = json.loads(
                subprocess.check_output(
                    [sys.executable, scripts / "mcp_session.py", "--call", "runFlash"],
                    stdin=args,
                    text=True,
                )
            )
        assert not response.get("isError")
        payload = json.loads(response["content"][0]["text"])
        assert payload["status"] == "success" and payload["provenance"]["converged"]
        assert (
            payload["tool"] == "runFlash"
            and payload["qualityGate"]["verdict"] == "passed"
        )
        for name in ("pvt-agent", "neqsim-fluid-quality-check"):
            assert name in run(sys.executable, scripts / "catalog.py", name)
    checker = FluidQualityChecker(required_components=("methane", "water"))
    assert checker.check(result["feed_mole_fraction"]).is_usable
    assert not checker.check({"methane": 0.9, "water": -0.1}).is_usable

    wheel = distribution("neqsim")
    jars = [wheel.locate_file(p) for p in wheel.files if str(p).endswith(".jar")]
    assert len(jars) == 1
    lines = run("java", "-cp", jars[0], ROOT / "tests/FlashReference.java").splitlines()
    java = {}
    for line in lines:
        if line.startswith("PHASE\t"):
            _, phase, beta, methane, water = line.split("\t")
            java[phase] = [float(beta), float(methane), float(water)]
    phases = result["phases"]
    assert len(phases) == 2 and {p["phase"] for p in phases} == set(java) == {
        "gas",
        "aqueous",
    }
    assert set(payload["data"]["flash"]["phases"]) == set(java)
    assert payload["data"]["flash"]["numberOfPhases"] == 2
    fluid = payload["data"]["fluid"]
    flows = {
        name: float(fluid["conditions"][name]["molar flow"]["value"]) for name in java
    }
    assert all(
        fluid["conditions"][name]["molar flow"]["unit"] == "mole/hr" for name in java
    )
    for phase in phases:
        composition = phase["composition"]
        actual = [phase["mole_fraction"], composition["methane"], composition["water"]]
        name = phase["phase"]
        mcp = [flows[name] / sum(flows.values())]
        for component in ("methane", "water"):
            entry = fluid["composition"][name][component]
            assert entry["unit"] == "mole fraction"
            mcp.append(float(entry["value"]))
        assert all(
            math.isclose(a, b, abs_tol=1e-8, rel_tol=0)
            for a, b in zip(actual, mcp, strict=True)
        )
        assert all(
            math.isclose(a, b, abs_tol=1e-10, rel_tol=0)
            for a, b in zip(actual, java[phase["phase"]], strict=True)
        )
    # The direct API also exposes component fugacity coefficients. Check equality of
    # x_i * phi_i across the two equilibrium phases at their common pressure.
    for name in result["feed_mole_fraction"]:
        activities = [
            p["composition"][name] * p["fugacity_coefficients"][name] for p in phases
        ]
        assert activities[0] > 0 and math.isclose(*activities, abs_tol=0, rel_tol=1e-5)
    assert java["gas"][1] > 0.99 and java["aqueous"][2] > 0.99
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
