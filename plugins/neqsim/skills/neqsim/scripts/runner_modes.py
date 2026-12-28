"""Select a published stable runner or build the current NeqSim master."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from mcp_session import file_sha256, launch_profile

REPO = "https://github.com/equinor/neqsim"
API = "https://api.github.com/repos/equinor/neqsim"
MODES = ("stable", "development")


def metadata(endpoint):
    request = Request(API + endpoint, headers={"User-Agent": "neqsim-plugin"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def stable_release():
    release = metadata("/releases/latest")
    tag = release["tag_name"]
    if (release["draft"] or release["prerelease"]
            or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag)):
        raise ValueError("Expected a published stable NeqSim release")
    name = f"neqsim-mcp-server-{tag[1:]}-runner.jar"
    assets = [a for a in release["assets"] if a["name"] == name]
    if len(assets) != 1 or not re.fullmatch(
        r"sha256:[0-9a-f]{64}", assets[0].get("digest") or ""
    ):
        raise ValueError(f"No unique SHA-256 checked MCP runner for {tag}")
    return tag, name, assets[0]["digest"][7:]


def master_commit():
    """Ask GitHub's API for master, or git when the host refuses the API."""
    try:
        return metadata("/commits/master")["sha"]
    except OSError as exc:
        print(f"GitHub API lookup failed ({exc}). Reading master with git ls-remote.",
              file=sys.stderr)
    reply = subprocess.check_output(
        ["git", "ls-remote", REPO + ".git", "refs/heads/master"], text=True,
        stdin=subprocess.DEVNULL, timeout=60,
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
    )
    return reply.split("\t")[0]


def maven_command(root):
    """Use the Maven wrapper, or an installed Maven when the wrapper cannot start.

    Only the start-up is probed, so a failed build is never repeated with another Maven.
    """
    wrapper = str(root / ("mvnw.cmd" if os.name == "nt" else "mvnw"))
    probe = subprocess.run([wrapper, "-v"], cwd=root, stdin=subprocess.DEVNULL, stdout=sys.stderr)
    installed = shutil.which("mvn")
    if probe.returncode == 0 or not installed:
        return wrapper
    print(f"The Maven wrapper did not start. Building with the installed Maven: {installed}",
          file=sys.stderr)
    return installed


def build_master(root, commit):
    """Use the upstream MCP release reactor and check it against compiled classes."""
    def run(*args):
        try:
            subprocess.run(args, cwd=root, stdin=subprocess.DEVNULL, stdout=sys.stderr, check=True)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"NeqSim development build failed at {Path(args[0]).name} "
                f"for {commit} (exit {exc.returncode}). See build output on stderr."
            ) from exc

    run("git", "init", "-q")
    run("git", "fetch", "--quiet", "--depth=1", REPO + ".git", commit)
    actual = subprocess.check_output(["git", "rev-parse", "FETCH_HEAD"], cwd=root, text=True)
    if actual.strip() != commit:
        raise ValueError("Fetched NeqSim commit differs from master resolution")
    run("git", "checkout", "--quiet", "--detach", "FETCH_HEAD")
    run(sys.executable, "devtools/build_engineering_coverage.py")
    run(sys.executable, ".github/scripts/release_versions.py")
    version = ET.parse(root / "pom.xml").findtext("{*}properties/{*}revision")
    if not version:
        raise ValueError("Missing reactor revision")
    run(maven_command(root), "-B", "-ntp", "-Pserver", "clean", "package",
        "-Dneqsim.version=" + version, "-Dmaven.test.skip=true", "-Dmaven.javadoc.skip=true",
        "-Djacoco.skip=true")
    run(sys.executable, "neqsim-mcp-server/tests/protocol/test_artifact_version_contract.py")
    jars = list((root / "neqsim-mcp-server/target").glob("neqsim-mcp-server-*-runner.jar"))
    if len(jars) != 1:
        raise ValueError("Expected one NeqSim MCP reactor runner")
    return jars[0]


def resolve(mode, cache):
    if mode not in MODES:
        raise ValueError("Choose stable or development")
    if os.environ.get("NEQSIM_OFFLINE") == "1":
        raise ValueError("Cannot check the latest runner offline")
    if os.environ.get("NEQSIM_MCP_JAR") or os.environ.get("NEQSIM_MCP_VERSION"):
        raise ValueError("Unset NEQSIM_MCP_JAR and NEQSIM_MCP_VERSION before choosing a mode")
    cache.mkdir(parents=True, exist_ok=True)
    if mode == "stable":
        tag, name, digest = stable_release()
        jar = cache / name
        if not jar.is_file() or file_sha256(jar) != digest:
            with TemporaryDirectory(dir=cache) as tmp:
                staged = Path(tmp) / name
                url = f"{REPO}/releases/download/{tag}/{name}"
                with urlopen(url, timeout=180) as src, staged.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                if file_sha256(staged) != digest:
                    raise ValueError("Stable runner checksum mismatch")
                staged.replace(jar)
        return jar, {"mode": mode, "tag": tag, "sha256": digest}

    commit = master_commit()
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Invalid NeqSim master commit")
    folder = cache / ("master-" + commit)
    jar = folder / "runner.jar"
    if not folder.exists():
        with TemporaryDirectory(dir=cache) as tmp:
            work = Path(tmp)
            built = build_master(work, commit)
            stage = work / "verified"
            stage.mkdir()
            built.replace(stage / jar.name)
            (stage / "sha256").write_text(file_sha256(stage / jar.name), encoding="ascii")
            try:
                stage.rename(folder)
            except OSError:
                if not folder.is_dir():
                    raise
    digest = (folder / "sha256").read_text(encoding="ascii")
    if file_sha256(jar) != digest:
        raise ValueError(f"Development runner checksum mismatch. Remove {folder} and rebuild.")
    return jar, {"mode": mode, "commit": commit, "sha256": digest}


def activate(mode):
    launch_profile()
    cache = Path(os.getenv("NEQSIM_MCP_CACHE", "~/.cache/neqsim-session")).expanduser().resolve()
    jar, identity = resolve(mode, cache)
    os.environ["NEQSIM_MCP_JAR"] = str(jar)
    print(json.dumps({"neqsim_runner": identity}), file=sys.stderr)
    return identity
