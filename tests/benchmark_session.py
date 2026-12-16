"""Replay 01 and 16 from the session archive. Keep transport timings separate from solver time."""

import asyncio
import hashlib
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from zipfile import ZipFile
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


def check_release_boundaries(detached, sender, kit, full_command, saved, trial, proof):
    """A correct receipt must not override conflicting or absent release information."""

    def reject(command, message):
        failed = subprocess.run(
            [*command, "--trial", trial, *proof],
            env={**os.environ, "NEQSIM_MCP_JAR": str(saved)},
            capture_output=True,
            text=True,
        )
        assert (
            failed.returncode and not failed.stdout and message in failed.stderr
        ), failed.stderr

    check = [*sender, "--verify", saved]
    marker = detached / "references/session.json"
    identity = json.loads(marker.read_bytes())
    for field, value, message in (
        ("source_revisions", {}, "disagrees with source pins"),
        ("version", "", "Invalid NeqSim session version"),
        ("version", "0.0.1", "Incompatible public case"),
        ("name", "unrelated", "Unexpected NeqSim session identity"),
    ):
        marker.write_text(json.dumps({**identity, field: value}))
        reject(check, message)
    marker.unlink()
    reject(check, "Incompatible public case")

    # Use disposable copies in the extracted study kit only.
    with ZipFile(kit / "dist/neqsim.zip") as bundle:
        bundle.extractall(kit / "session")
    session = kit / "session"
    (session / "plugin.json").write_text(
        json.dumps({"name": "neqsim", "version": "0.0.1"})
    )
    reject(
        [
            *sender[:3],
            session / "skills/neqsim/scripts/replay_water.py",
            "--verify",
            saved,
        ],
        "Conflicting NeqSim session versions",
    )
    for wrong in ("neqsim", "neqsim-community"):
        with ZipFile(kit / "dist/neqsim-public-packs.zip", "w") as bundle:
            bundle.writestr("sources.json", json.dumps(identity["source_revisions"]))
            for name in ("neqsim", "neqsim-community"):
                version = "0.0.1" if name == wrong else identity["version"]
                bundle.writestr(
                    f"{name}/plugin.json",
                    json.dumps({"name": name, "version": version}),
                )
        reject(full_command, f"Incompatible full pack release for {wrong}")


async def benchmark(folder):
    scripts = folder / "skills/neqsim/scripts"
    sys.path.insert(0, str(scripts))
    from mcp_session import available_tools, open_session, verified, resolve_jar
    from water_lab import check, study

    assert verified(resolve_jar()), "Benchmark requires the pinned release JAR"
    output = folder / "worked"
    # The lesson must work in a host without the Python SDK, wheel or JPype.
    issued = json.loads(
        subprocess.check_output(
            [sys.executable, "-I", "-S", scripts / "water_lab.py", output]
        )
    )
    assert issued["route"] == "local-stdio" and issued["tools"] > 0
    assert issued == json.loads((output / "receipt.json").read_bytes())
    assert (output / "exercise.md").read_bytes() == (
        scripts.parent / "references/water-lab.md"
    ).read_bytes()
    rows = json.loads((output / "results.json").read_bytes())
    assert [r["temperature_C"] for r in rows] == [20, 25, 30]
    assert [r["gas_water_ppm_mol_wet"] for r in rows] == issued["wet_gas_water_ppm_mol"]
    key = (output / "solution.md").read_text(encoding="utf-8")
    assert all(
        term in key
        for term in ("Water balance", "0.01030%", "53.19", issued["artifact_sha256"])
    )
    # Keep the fugacity and phase comparisons on a separate, direct JVM.
    cases = study()
    ElementTree.parse(output / "water.svg")
    # Capture through the dependency-free session client and verify in a
    # separate process after moving the artifact outside the plugin tree.
    command = [sys.executable, "-I", "-S", scripts / "replay_water.py"]
    with TemporaryDirectory() as retrieval:
        saved = Path(retrieval) / "retrieved.json"
        original = output / "case.json"

        def receipt(*args, sender=command):
            result = json.loads(subprocess.check_output([*sender, *args]))
            if sys.platform == "linux":
                assert result["runner_peak_rss_bytes"] > 0
            print(json.dumps(result))
            return result

        saved.write_bytes(original.read_bytes())
        digest = hashlib.sha256(saved.read_bytes()).hexdigest()
        assert issued["artifact_sha256"] == digest and not issued["transfer_checked"]
        verified_file = receipt("--verify", saved, "--sha256", digest.upper())
        assert verified_file["artifact_sha256"] == digest
        assert verified_file["transfer_checked"]
        capture = json.loads(saved.read_text())
        for row, raw in zip(rows, capture["results"], strict=True):
            assert all(row[k] == v for k, v in raw.items())
        # Replay the published attachment with its own release only. Use
        # numerical tolerances for results, not a hash of a new simulation.
        version = capture["case"]["plugin_version"]
        if version == "0.1.14":
            public = ROOT / "benchmarks" / "wet-gas-0.1.14.json"
            checksum = (
                "51f3f921f7d80ad8d9f6623f6911d162a28335333a766a29491ddb02c114a664"
            )
            assert checksum in (ROOT / "benchmarks/README.md").read_text(
                encoding="utf-8"
            )
            assert receipt("--verify", public, "--sha256", checksum)["transfer_checked"]
            # The earlier 0.1.13 build used a different community catalog.
            # Its valid digest must not override a source revision mismatch.
            from replay_water import compare

            archived = ROOT / "benchmarks" / "wet-gas-0.1.13.json"
            old_digest = (
                "5951f53307d2f7e3045a0a63b945868bb150aecde44cd9d6ec130df885e132e1"
            )
            raw = archived.read_bytes()
            assert hashlib.sha256(raw).hexdigest() == old_digest
            mismatch = Path(retrieval) / "different-catalog.json"
            altered = json.loads(public.read_bytes())
            altered["case"]["source_revisions"] = json.loads(raw)["case"]["source_revisions"]
            mismatch.write_text(json.dumps(altered), encoding="utf-8")
            for incompatible in (archived, mismatch):
                incompatible_digest = hashlib.sha256(incompatible.read_bytes()).hexdigest()
                failed = subprocess.run(
                    [*command, "--verify", incompatible, "--sha256", incompatible_digest],
                    capture_output=True,
                    text=True,
                )
                assert failed.returncode != 0 and not failed.stdout
                assert "Incompatible public case" in failed.stderr, failed.stderr
            compare(capture["results"], json.loads(raw)["results"])
        handoff = capture["case"]["workflow"][0]
        assert handoff["id"] == "pvt-agent"
        check_skill = handoff["skills"][0]
        assert check_skill["id"] == "neqsim-fluid-quality-check"
        assert check_skill["calculation_basis"] == "screening"
        selection = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    scripts / "catalog.py",
                    "--resolve",
                    "pvt-agent",
                    "--source",
                    "community",
                    "--kind",
                    "agent",
                    "--revision",
                    handoff["revision"],
                ]
            )
        )
        expected = [selection["workflow"], *selection["required_skills"]]
        for step, entry in zip([handoff, *handoff["skills"]], expected, strict=True):
            assert step["source"] == entry["repo"] + "/" + entry["path"]
            for field in ("id", "revision", "calculation_basis"):
                assert step[field] == entry[field]
        for row, direct in zip(capture["results"], cases, strict=True):
            assert row["temperature_K"] == direct["temperature_K"]
            phases = {p["phase"]: p for p in row["phases"]}
            for expected in direct["phases"]:
                phase = phases[expected["phase"]]
                assert abs(phase["mole_fraction"] - expected["mole_fraction"]) <= 1e-8
                for name, value in expected["composition"].items():
                    assert abs(phase["composition"][name] - value) <= 1e-8
        # Use only the extracted portable kit, without the original checkout.
        kit = Path(retrieval) / "kit"
        with ZipFile(ROOT / "dist/neqsim-gas-water-study.zip") as archive:
            archive.extractall(kit)
        full_command = [
            sys.executable,
            "-I",
            "-S",
            kit / "tests/full_pack_replay.py",
            saved,
        ]
        # Physical identity, not list order, defines each phase.
        capture["results"][0]["phases"].reverse()
        saved.write_text(json.dumps(capture))
        subprocess.run([*command, "--verify", saved], check=True)

        def rejected(message, *args, **env):
            for verifier in ([*command, "--verify", saved], full_command):
                process = subprocess.run(
                    [*verifier, *args],
                    capture_output=True,
                    text=True,
                    env={**os.environ, **env},
                )
                assert (
                    process.returncode != 0 and message in process.stderr
                ), process.stderr
                assert not process.stdout, process.stdout

        # A byte-identical public example can pass ordinary digest verification.
        # An evaluator supplies a separate ID before each live client trial.
        invalid = {"NEQSIM_MCP_JAR": str(saved)}

        def new_trial():
            return subprocess.check_output(
                [*command, "--new-trial"], text=True, env={**os.environ, **invalid}
            ).strip()

        trial = new_trial()
        other = new_trial()
        assert trial != other
        assert not verified_file["trial_checked"]
        saved.write_bytes(original.read_bytes())
        rejected(
            "Missing or mismatched trial ID",
            "--trial",
            trial,
            "--sha256",
            digest,
            **invalid,
        )
        tagged = output / "trial.json"
        # Some hosts expose only the imported skill, without the parent manifest.
        # Issue the trial there, then replay it in both complete installations.
        detached = Path(retrieval) / "skill only"
        shutil.copytree(
            scripts.parent, detached, ignore=shutil.ignore_patterns("__pycache__")
        )
        sender = [sys.executable, "-I", "-S", detached / "scripts/replay_water.py"]
        ticket = receipt("--capture", tagged, "--trial", trial, sender=sender)
        assert ticket["trial"] == trial and not ticket["trial_checked"]
        saved.write_bytes(tagged.read_bytes())
        assert json.loads(saved.read_bytes())["case"] == capture["case"]
        proof = ["--sha256", ticket["artifact_sha256"]]
        rejected("Missing or mismatched trial ID", "--trial", other, *proof, **invalid)
        rejected("Missing or mismatched trial ID", *proof, **invalid)
        rejected("requires --sha256", "--trial", trial, **invalid)
        rejected(
            "Expected a public trial ID", "--trial", "untrusted", *proof, **invalid
        )
        rejected("SHA-256 mismatch", "--trial", trial, "--sha256", digest, **invalid)
        # A matching digest cannot make ambiguous JSON a valid attachment.
        duplicate = tagged.read_bytes().replace(
            b'"trial":', b'"trial": "stale", "trial":', 1
        )
        saved.write_bytes(duplicate)
        rejected(
            "Duplicate JSON field",
            "--trial",
            trial,
            "--sha256",
            hashlib.sha256(duplicate).hexdigest(),
            **invalid,
        )
        saved.write_bytes(tagged.read_bytes())
        checked = receipt("--verify", saved, "--trial", trial, *proof)
        full = json.loads(
            subprocess.check_output([*full_command, "--trial", trial, *proof], cwd=kit)
        )
        assert full["route"] == "full-pack-stdio"
        for field in ("trial", "trial_checked", "transfer_checked", "artifact_sha256"):
            assert full[field] == checked[field]
        assert full["aqueous_screen"]["n_points"] == 6
        print(json.dumps(full, allow_nan=False))
        assert (
            checked["trial"] == trial
            and checked["trial_checked"]
            and checked["transfer_checked"]
        )
        saved.write_text(json.dumps(capture))
        # The reordered phases are equivalent, but this is a different file.
        rejected("SHA-256 mismatch", "--sha256", digest, **invalid)
        # A feed screen must never be promoted to solver evidence in transit.
        check_skill["calculation_basis"] = "neqsim-java"
        saved.write_text(json.dumps(capture))
        rejected("Incompatible public case", **invalid)
        check_skill["calculation_basis"] = "screening"
        saved.write_bytes(b" " * 65537)
        rejected("exceeds 64 KiB", **invalid)
        saved.write_text(
            original.read_text().replace(
                '"status": "success"', '"status": "failed", "status": "success"', 1
            )
        )
        rejected("Duplicate JSON field", **invalid)
        for field, bad in (
            ("status", "failed"),
            ("converged", False),
            ("quality_gate", "failed"),
        ):
            record = json.loads(original.read_bytes())
            record["results"][0][field] = bad
            saved.write_text(json.dumps(record))
            rejected("Rejected failed or unqualified saved flash", **invalid)
        saved.write_text(json.dumps(capture))
        # Reject a non-runner override even though ordinary local sessions
        # allow an explicit operator-provided JAR.
        rejected("pinned release runner", NEQSIM_MCP_JAR=str(saved))
        capture["results"][0]["temperature_K"] += 1
        saved.write_text(json.dumps(capture))
        rejected("Numerical mismatch")
        capture["results"][0]["temperature_K"] -= 1
        pins = capture["case"]["source_revisions"]
        previous = pins["neqsim"]
        pins["neqsim"] = "0" * 40
        saved.write_text(json.dumps(capture))
        rejected("Incompatible public case")
        pins["neqsim"] = previous
        capture["case"]["requests"][0]["pressureUnit"] = "barg"
        saved.write_text(json.dumps(capture))
        rejected("Incompatible public case", **invalid)
        assert subprocess.run(
            [*command, "--capture", saved], capture_output=True
        ).returncode
        assert json.loads(saved.read_text()) == capture
        saved.write_bytes(tagged.read_bytes())
        check_release_boundaries(detached, sender, kit, full_command, saved, trial, proof)
    broken = json.loads(json.dumps(cases[0]))
    for phase in broken["phases"]:
        phase["mole_fraction"] *= 2
        for component in phase["composition"]:
            phase["composition"][component] /= 2
    try:
        check(broken)
    except ValueError as error:
        assert "phase fractions" in str(error)
    else:
        raise AssertionError("Unnormalized phases concealed by exact component balance")
    args = json.loads((scripts.parent / "references/methane-water.json").read_text())
    start = perf_counter()
    times = []
    async with open_session() as session:
        tools = await available_tools(session)
        assert "runFlash" in tools
        startup = perf_counter() - start
        # Return to the original temperature to expose leaked JVM state.
        for case in [cases[0]] + cases * 4 + [cases[0]]:
            args["temperature"] = case["temperature_K"]
            t = perf_counter()
            response = await session.call_tool("runFlash", args)
            times.append(1000 * (perf_counter() - t))
            assert not response.isError
            payload = json.loads(response.content[0].text)
            assert (
                payload["status"] == "success"
                and payload["provenance"]["converged"] is True
            )
            assert payload["qualityGate"]["verdict"] == "passed"
            assert payload["data"]["flash"]["model"] == "CPA"
            assert sorted(payload["data"]["flash"]["phases"]) == ["aqueous", "gas"]
            fluid = payload["data"]["fluid"]
            flows = {}
            for phase in case["phases"]:
                name = phase["phase"]
                flow = fluid["conditions"][name]["molar flow"]
                assert flow["unit"] == "mole/hr"
                flows[name] = float(flow["value"])
                for component, expected in phase["composition"].items():
                    x = fluid["composition"][name][component]
                    assert x["unit"] == "mole fraction"
                    assert math.isclose(
                        float(x["value"]), expected, abs_tol=1e-8, rel_tol=0
                    )
            for phase in case["phases"]:
                assert (
                    abs(
                        flows[phase["phase"]] / sum(flows.values())
                        - phase["mole_fraction"]
                    )
                    <= 1e-8
                )
    warm = sorted(times[1:])
    print(
        json.dumps(
            {
                "tools": len(tools),
                "startup_and_discovery_s": startup,
                "first_flash_ms": times[0],
                "warm_calls": len(warm),
                "warm_median_ms": statistics.median(warm),
                "warm_max_ms": max(warm),
            }
        )
    )
    for field in ("composition", "fugacity_coefficients"):
        broken = json.loads(json.dumps(cases[0]))
        broken["phases"][0][field]["water"] *= 0.5
        try:
            check(broken)
        except ValueError:
            continue
        raise AssertionError(f"Accepted invalid {field}")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        with ZipFile(ROOT / "dist/neqsim.zip") as bundle:
            bundle.extractall(tmp)
        asyncio.run(benchmark(Path(tmp)))
