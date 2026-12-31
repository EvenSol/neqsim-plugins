"""Emit the manual's eight scale calls or check their plugin MCP batch results.

This is a versioned regression replay for v4.0.0-alpha.2, not a chemistry
implementation or a qualification against measured water samples.
"""
import argparse
import json
import math
from pathlib import Path

WATER = {
    "pressure_bara": 100.0,
    "pH": 6.4,
    "na_mgL": 28000.0,
    "cl_mgL": 46000.0,
    "so4_mgL": 180.0,
    "hco3_mgL": 320.0,
    "ba_mgL": 120.0,
    "ca_mgL": 1800.0,
}
ANALYSES = (
    "electrolyteScale",
    "multiMineralScale",
    "electrolyteScaleEquilibrium",
    "electrolyteMultiScaleEquilibrium",
)


def arguments():
    calls = []
    for analysis in ANALYSES:
        for key, value in (("temperature_C", 80.0), ("temperature_K", 353.15)):
            spec = dict(WATER, analysis=analysis, **{key: value})
            if analysis == "electrolyteScaleEquilibrium":
                spec["mineral"] = "BaSO4"
            calls.append({"chemistryJson": json.dumps(spec)})
    return calls


def metrics(analysis, data):
    if analysis == "electrolyteScale":
        return data["baso4SaturationIndex"], None
    if analysis == "multiMineralScale":
        mineral = data["minerals"]["BaSO4"]
        return mineral["initialSI"], mineral["precipitated_mgL"]
    mineral = data if analysis == "electrolyteScaleEquilibrium" else data["mineralResults"]["BaSO4"]
    return math.log10(mineral["initialSaturationRatio"]), 1000 * mineral["precipitatedMass_g"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(path):
    responses = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    require(len(responses) == 8, "Expected exactly eight MCP responses")
    reference = ((1.549477, None), (1.549477, 193.6158), (1.554267, 193.7774), (1.554267, 193.7774))
    for i, analysis in enumerate(ANALYSES):
        pair = []
        for response in responses[2 * i : 2 * i + 2]:
            require(not response.get("isError"), f"{analysis}: MCP error")
            result = json.loads(response["content"][0]["text"])
            require(result["status"] == "success" and result["analysis"] == analysis, f"{analysis}: failed or wrong analysis")
            data = result["data"]
            gate = result["qualityGate"]["verdict"]
            if i == 0:
                temperature, pressure = data["temperatureC"], data["pressureBara"]
            elif i == 1:
                conditions = data["conditions"]
                temperature, pressure = conditions["temperature_C"], conditions["pressure_bara"]
            else:
                temperature, pressure = data["temperature_K"] - 273.15, data["pressure_bara"]
            require(math.isclose(temperature, 80.0, abs_tol=1e-9), f"{analysis}: wrong temperature")
            require(math.isclose(pressure, 100.0, abs_tol=1e-9), f"{analysis}: wrong pressure")
            if i < 2:
                require(gate == "passed", f"{analysis}: unexpected quality gate {gate}")
            else:
                require(gate == "warning", f"{analysis}: applicability warning missing")
                require(data["publicationReady"] is False, f"{analysis}: publication readiness must remain false")
                require(any("pH" in warning and "not used" in warning for warning in data["warnings"]), f"{analysis}: pH warning missing")
                if i == 3:
                    require(any("CaCO3" in warning and "Ba++" in warning for warning in data["warnings"]), f"{analysis}: carbonate/sulfate boundary missing")
            si, mass = metrics(analysis, data)
            ref_si, ref_mass = reference[i]
            require(math.isclose(si, ref_si, abs_tol=0.005), f"{analysis}: SI changed: {si}")
            if ref_mass is not None:
                require(math.isclose(mass, ref_mass, abs_tol=0.2), f"{analysis}: barite mass changed: {mass}")
            pair.append((si, mass))
        require(math.isclose(pair[0][0], pair[1][0], rel_tol=0.0, abs_tol=1e-10), f"{analysis}: Celsius/Kelvin SI mismatch")
        if pair[0][1] is not None:
            require(math.isclose(pair[0][1], pair[1][1], rel_tol=0.0, abs_tol=1e-9), f"{analysis}: Celsius/Kelvin mass mismatch")
        print(f"{analysis}: C/K match; SI={pair[0][0]:.6f}; barite mg/L={pair[0][1]}")
    print("All eight responses passed the versioned input/result regression checks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=Path, help="Check JSON Lines output from the plugin's --batch command")
    args = parser.parse_args()
    if args.check is not None:
        check(args.check)
    else:
        print(json.dumps(arguments(), indent=2))
