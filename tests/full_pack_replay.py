"""Verify the installed session record through the separate public pack launcher."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def aqueous_screen(session, community, request):
    """Screen dissolved methane independently of the fixed replay at 40 bara."""
    from mcp_stdio import invoke
    from replay_water import extract

    sys.path.insert(0, str(community / "skills/neqsim-thermoml-experimental-data/src"))
    from thermoml_experimental_data import DataPoint, compare_points, pressure_to_bara

    # NIST ThermoML, DOI below, dataset 1, rows 9–14. See benchmarks/README.md.
    measured = (
        (3200, 0.0424),
        (4111, 0.0527),
        (4989, 0.0638),
        (6539, 0.0812),
        (8675, 0.0993),
        (10360, 0.1141),
    )
    assert request["temperature"] == 298.15 and request["temperatureUnit"] == "K"
    assert request["pressureUnit"] == "bara"
    points = [
        DataPoint(
            doi="10.1016/j.fluid.2015.03.041",
            dataset=1,
            components=("water", "methane"),
            property_name="Methane molality",
            unit="mol/kg",
            phase="Liquid",
            value=value,
            uncertainty=0.0043,
            temperature_k=298.15,
            # Integer kPa in the source means two decimal places in bara.
            pressure_bara=round(pressure_to_bara(kpa, "kPa"), 2),
            mole_fractions={},
            other={},
        )
        for kpa, value in measured
    ]

    def predict(point):
        args = dict(request, pressure=point.pressure_bara)
        result = extract(invoke(session, "runFlash", args), args)
        if result["warnings"] or result["applicability_warnings"]:
            raise AssertionError("Review solver warnings before scoring this point")
        phases = {p["phase"]: p["composition"] for p in result["phases"]}
        x = phases["aqueous"]
        # kg of water solvent per mol of water from pinned NeqSim COMP.csv.
        return x["methane"] / (x["water"] * 0.018015)

    # Evaluate first. A failed tool call must halt this benchmark rather
    # than being converted into a skipped point by the generic scorer.
    predictions = {point.pressure_bara: predict(point) for point in points}
    score = compare_points(points, lambda point: predictions[point.pressure_bara])
    assert score.n_points == len(measured) and score.n_skipped == 0
    assert score.fraction_within_uncertainty == 1.0
    # Deliberately substitute mol/g for mol/kg and require rejection.
    wrong = compare_points(
        points, lambda point: predictions[point.pressure_bara] / 1000
    )
    assert wrong.fraction_within_uncertainty == 0
    return score.to_dict()


def check_runtime(core, refs, members):
    """Verify the paired launcher even when no local Java is available."""
    from mcp_session import JAR_NAME, JAR_URL, RELEASE, load_record

    index = load_record((refs / "public-pack.json").read_text(encoding="utf-8"))
    properties = "servers/neqsim-mcp-server.properties"
    launcher = "servers/NeqsimMcpLauncher.java"
    for name in ("mcp.json", properties, launcher):
        key = "neqsim/" + name
        if members.count(key) != 1 or key not in index:
            raise ValueError(f"Missing or ambiguous full pack runtime file: {name}")
        data = (core / name).read_bytes()
        if [len(data), hashlib.sha256(data).hexdigest()] != index[key]:
            raise ValueError(f"Mismatched full pack runtime file: {name}")

    config = load_record((core / "mcp.json").read_text(encoding="utf-8"))
    expected = {"type": "stdio", "command": "java", "args": ["${PLUGIN_ROOT}/" + launcher]}
    if config["mcpServers"]["neqsim"] != expected:
        raise ValueError("Unexpected full pack runtime command")
    lines = (core / properties).read_text(encoding="utf-8").splitlines()
    settings = [line for line in lines if line and not line.startswith("#")]
    if sorted(settings) != sorted([
        f"version={RELEASE}", f"jar={JAR_NAME}", "download=" + JAR_URL.removesuffix(JAR_NAME)
    ]):
        raise ValueError("Unexpected full pack runtime properties")


def stage_receiver(archive, full, refs, case):
    """Stage only the files used by case 01, including for offline receipt checks."""
    from mcp_session import load_record

    members = archive.namelist()
    index = load_record((refs / "public-pack.json").read_text(encoding="utf-8"))

    def read(name):
        if members.count(name) != 1 or name not in index:
            raise ValueError(f"Missing or ambiguous full pack dependency: {name}")
        with archive.open(name) as stream:
            return stream.read(index[name][0] + 1)

    identity = {"sources.json": read("sources.json")}
    if load_record(identity["sources.json"].decode()) != case["source_revisions"]:
        raise ValueError("Full pack source pins disagree with session")
    for name in ("neqsim", "neqsim-community"):
        key = f"{name}/plugin.json"
        identity[key] = read(key)
        manifest = load_record(identity[key].decode())
        if manifest["name"] != name or manifest["version"] != case["plugin_version"]:
            raise ValueError(f"Incompatible full pack release for {name}")

    for key in (
        "neqsim/mcp.json",
        "neqsim/servers/NeqsimMcpLauncher.java",
        "neqsim/servers/neqsim-mcp-server.properties",
    ):
        if members.count(key) != 1:
            raise ValueError(f"Missing or ambiguous full pack runtime file: {key}")
        archive.extract(key, full)
    check_runtime(full / "neqsim", refs, members)

    # Take the inventory from the trusted session, never from the incoming ZIP.
    # Unlisted modules and bytecode must not enter either import directory.
    community = "neqsim-community/"
    files = [
        community + "agents/pvt-agent.md",
        community + "com.github.copilot/agents/pvt-agent.agent.md",
    ]
    for skill, package in (
        ("neqsim-fluid-quality-check", "fluid_quality_check"),
        ("neqsim-thermoml-experimental-data", "thermoml_experimental_data"),
    ):
        folder = f"{community}skills/{skill}/"
        files.append(folder + "SKILL.md")
        prefix = f"{folder}src/{package}/"
        modules = [
            key for key in index
            if key.startswith(prefix) and key.endswith(".py")
            and key[len(prefix):].removesuffix(".py").isidentifier()
        ]
        if prefix + "__init__.py" not in modules:
            raise ValueError(f"Missing full pack dependency index for {skill}")
        files.extend(modules)

    for key in [*identity, *files]:
        data = identity[key] if key in identity else read(key)
        if [len(data), hashlib.sha256(data).hexdigest()] != index[key]:
            raise ValueError(f"Mismatched full pack dependency: {key}")
        if key in files:
            path = full / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def verify(
    session_root,
    attachment,
    sha256,
    trial,
    *,
    check_only=False,
    from_jpype=False,
    request_path=None,
    request_sha256=None,
):
    # Run with python -I -S. Ambient installations must not mask missing files.
    sys.path.insert(0, str(session_root / "skills/neqsim/scripts"))
    from mcp_stdio import StdioSession, invoke, java_environment, resolve_jar, verified
    from replay_water import (
        check_request,
        check_session_profile,
        compare_replay,
        contract,
        direct_contract,
        extract,
        read_replay,
        runtime_identity,
    )

    case = contract()
    source = direct_contract(case) if from_jpype else case
    request_digest, required = check_request(
        source, trial, request_path, request_sha256, check_only=check_only
    )
    saved, digest = read_replay(
        attachment, source, sha256, trial, request_digest=request_digest
    )
    with TemporaryDirectory() as tmp:
        full = Path(tmp)
        core = full / "neqsim"
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as archive:
            stage_receiver(archive, full, session_root / "skills/neqsim/references", case)
        if check_only:
            from replay_water import attachment_receipt

            return attachment_receipt(source, digest, trial, request_digest)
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
        feed = case["requests"][0]["components"]
        assert checker.check(
            json.loads(feed) if isinstance(feed, str) else feed
        ).is_usable
        assert not checker.check({"methane": 0.9, "water": -0.1}).is_usable

        jar = resolve_jar()
        if not verified(jar):
            raise ValueError("Qualification requires the pinned release runner")
        env = java_environment()
        env.update(
            NEQSIM_MCP_JAR=str(jar), PLUGIN_ROOT=str(core), PATH=os.environ["PATH"]
        )
        command = ["java", str(core / "servers/NeqsimMcpLauncher.java")]
        with StdioSession(command, env) as session:
            profile = check_session_profile(session, required)
            assert "runFlash" in session.tools()
            results = [
                extract(invoke(session, "runFlash", request), request)
                for request in case["requests"]
            ]
            compare_replay(results, saved, from_jpype)
            screen = aqueous_screen(session, community, case["requests"][1])
        receipt = {
            "operation": "verified",
            "route": "full-pack-stdio",
            "source_route": source["route"],
            **runtime_identity(source, "source"),
            **runtime_identity(case, "execution"),
            "artifact_sha256": digest,
            "transfer_checked": sha256 is not None,
            "trial": trial,
            "trial_checked": trial is not None,
            "wet_gas_water_ppm_mol": [
                row["phases"][0]["composition"]["water"] * 1e6 for row in results
            ],
            "aqueous_screen": screen,
        }
        if profile:
            receipt["verified_profile"] = profile
        if request_digest:
            receipt["request_sha256"] = request_digest
            receipt["request_checked"] = True
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "session_root",
        type=Path,
        nargs="?",
        help="trusted extracted session plugin (defaults to the bundled session ZIP)",
    )
    parser.add_argument("attachment", type=Path, help="retrieved case 01 JSON")
    parser.add_argument(
        "--request", type=Path, help="original unexecuted case 01 request"
    )
    parser.add_argument("--request-sha256", help="digest issued at preparation")
    parser.add_argument(
        "--check", action="store_true", help="check a trial file without running a solver"
    )
    parser.add_argument("--trial", help="ID supplied before capture")
    parser.add_argument("--sha256", help="digest from the sender's receipt")
    parser.add_argument(
        "--from-jpype", action="store_true", help="expect a tagged direct capture"
    )
    args = parser.parse_args()
    if not __debug__:
        parser.error("Qualification requires Python assertions")
    try:
        with TemporaryDirectory() as tmp:
            session = args.session_root
            if session is None:
                session = Path(tmp)
                with ZipFile(ROOT / "dist/neqsim.zip") as archive:
                    archive.extractall(session)
            receipt = verify(
                session,
                args.attachment,
                args.sha256,
                args.trial,
                check_only=args.check,
                from_jpype=args.from_jpype,
                request_path=args.request,
                request_sha256=args.request_sha256,
            )
        print(json.dumps(receipt, allow_nan=False))
    except (
        ValueError,
        ImportError,
        OSError,
        RuntimeError,
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
        AssertionError,
    ) as exc:
        parser.exit(1, f"Full pack verification failed: {exc or type(exc).__name__}\n")


if __name__ == "__main__":
    main()
