"""Run direct Python calculations on the runner that --mode selects.

Command line:  python scripts/python_engine.py --mode development my_study.py [ARGS]
In a kernel:   from python_engine import start; jneqsim, identity = start("development")

`from neqsim import jneqsim` starts Java with the JAR inside the wheel. The wheel
skips that JAR when Java is already running, so this starts Java first with the
MCP runner JAR. MCP and Python then use the same NeqSim commit and SHA-256.
"""
import argparse
import json
import os
from pathlib import Path
import runpy
import sys

SCRIPTS = str(Path(__file__).resolve().parent)
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)
import runner_modes

_ACTIVE = None


def start(mode="development"):
    """Start Java on the selected runner. Return the jneqsim package and its identity."""
    global _ACTIVE
    if os.environ.get("NEQSIM_REQUIRE_MCP") == "1":
        raise RuntimeError("NEQSIM_REQUIRE_MCP=1 rules out direct Python calculations")
    import jpype

    if jpype.isJVMStarted():
        if _ACTIVE and _ACTIVE["mode"] == mode:
            return jpype.JPackage("neqsim"), dict(_ACTIVE)
        raise RuntimeError(
            "Java already runs in this Python process and cannot change its NeqSim JAR. "
            "Start a fresh process and call start() before importing neqsim."
        )
    # The JAR is not exported through NEQSIM_MCP_JAR: that would block a later mode choice.
    cache = Path(os.getenv("NEQSIM_MCP_CACHE", "~/.cache/neqsim-session")).expanduser().resolve()
    jar, identity = runner_modes.resolve(mode, cache)
    options = ["-Xrs", *os.environ.get("NEQSIM_JVM_ARGS", "").split()]
    if os.environ.get("NEQSIM_JVM_MAX_HEAP"):
        options.append("-Xmx" + os.environ["NEQSIM_JVM_MAX_HEAP"])
    jpype.startJVM(*options, classpath=[str(jar)], convertStrings=False)
    jneqsim = jpype.JPackage("neqsim")
    source = jneqsim.thermo.system.SystemSrkEos.class_.getProtectionDomain().getCodeSource()
    loaded = Path(str(jpype.JClass("java.nio.file.Paths").get(source.getLocation().toURI())))
    if not loaded.samefile(jar):
        raise RuntimeError(f"NeqSim classes came from {loaded}, not the selected runner {jar}")
    _ACTIVE = identity
    print(json.dumps({"neqsim_python": identity}), file=sys.stderr)
    return jneqsim, dict(identity)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=runner_modes.MODES, required=True)
    parser.add_argument("script", type=Path)
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.script.is_file():
        parser.error(f"No such script: {args.script}")
    start(args.mode)
    sys.argv = [str(args.script), *args.arguments]
    sys.path.insert(0, str(args.script.resolve().parent))
    runpy.run_path(str(args.script), run_name="__main__")


if __name__ == "__main__":
    # A script that calls start() itself must see this module and its state.
    sys.modules["python_engine"] = sys.modules["__main__"]
    main()
