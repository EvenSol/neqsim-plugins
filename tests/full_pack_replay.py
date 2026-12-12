"""Verify the installed session record through the separate public pack launcher."""

import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def verify(session_root, record):
    # Run with python -I -S. Ambient installations must not mask missing files.
    sys.path.insert(0, str(session_root / "skills/neqsim/scripts"))
    from mcp_stdio import StdioSession, invoke, java_environment, resolve_jar, verified
    from replay_water import compare, contract, extract

    case = contract()
    assert record["case"] == case
    with TemporaryDirectory() as tmp:
        full = Path(tmp)
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as archive:
            archive.extractall(full)
        assert (
            json.loads((full / "sources.json").read_text()) == case["source_revisions"]
        )
        community = full / "neqsim-community"
        sys.path.insert(0, str(community / "skills/neqsim-fluid-quality-check/src"))
        from fluid_quality_check import FluidQualityChecker

        for path in (
            "agents/pvt-agent.md",
            "com.github.copilot/agents/pvt-agent.agent.md",
        ):
            assert "neqsim-fluid-quality-check" in (community / path).read_text(
                encoding="utf-8"
            )
        checker = FluidQualityChecker(required_components=("methane", "water"))
        assert checker.check(json.loads(case["requests"][0]["components"])).is_usable
        assert not checker.check({"methane": 0.9, "water": -0.1}).is_usable

        core = full / "neqsim"
        config = json.loads((core / "mcp.json").read_text())["mcpServers"]["neqsim"]
        assert config["command"] == "java" and config["type"] == "stdio"
        assert config["args"] == ["${PLUGIN_ROOT}/servers/NeqsimMcpLauncher.java"]
        jar = resolve_jar()
        assert verified(jar)
        env = java_environment()
        env.update(
            NEQSIM_MCP_JAR=str(jar), PLUGIN_ROOT=str(core), PATH=os.environ["PATH"]
        )
        command = ["java", str(core / "servers/NeqsimMcpLauncher.java")]
        with StdioSession(command, env) as session:
            assert "runFlash" in session.tools()
            results = [
                extract(invoke(session, "runFlash", request), request)
                for request in case["requests"]
            ]
        compare(results, record["results"])
        print("Public launcher and extracted community PVT workflow checks passed")


if __name__ == "__main__":
    verify(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()))
