"""Exercise NeqSim #6616 on one development server using a synthetic oil."""
import json
import math
from pathlib import Path
import sys

SKILL = Path(__file__).resolve().parents[1] / "plugins/neqsim/skills/neqsim"
sys.path.insert(0, str(SKILL / "scripts"))
import mcp_stdio
import runner_modes


def call(session, name, args):
    reply = mcp_stdio.invoke(session, name, args)
    if mcp_stdio.engineering_failed(reply):
        raise RuntimeError(f"{name} failed on synthetic oil")
    result = json.loads(reply["content"][0]["text"])
    assert result["status"] == "success", result["status"]
    return result["data"]


def main():
    identity = runner_modes.activate("development")
    with mcp_stdio.start("java") as session:
        tools = session.tools()
        assert "e300" in tools["runPVT"]["inputSchema"]["properties"]["pvtJson"]["description"]
        fixture = SKILL / "library/fluids/core/reservoir-black-oil-uncharacterized.lab.json"
        inputs = json.loads(fixture.read_text(encoding="utf-8"))
        oil = call(session, "characterizeFluid", inputs)
        expected = oil["after"]["pbBara"]
        assert expected > 0 and math.isfinite(expected)
        request = dict(e300=oil["e300"], temperature_C=inputs["reportJson"]["temperatureC"],
                       pressure_bara=300.0, experiment="saturationPressure")
        saturation = call(session, "runPVT", {"pvtJson": request})
        assert saturation["saturationPointType"] == "BUBBLE_POINT"
        actual = saturation["saturationPressure_bara"]
        print(identity["commit"], "characterization and replay (bara)", expected, actual)
        assert abs(actual - expected) <= 0.1
        request.update(experiment="CME", experimentConfig={"pressures_bara": [300.0, 250.0]})
        values = call(session, "runPVT", {"pvtJson": request})["density"]
        assert len(values) == 2 and all(math.isfinite(x) and x > 0 for x in values)
        print("CME densities", values)


if __name__ == "__main__":
    main()
