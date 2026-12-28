"""A picture of a process flow drawing that can be shown in the chat.

The draw.io file from `library.py` opens in draw.io, but a chat cannot render it. This script
makes the same kind of drawing with NeqSim's own `process-report` workflow (the pinned
`devtools` of equinor/neqsim): an A3 process flow sheet with ISO 10628 symbols, numbered
streams, a legend and a title block, as PNG and SVG. `library.py` calls it after every
`show`, `run`, `save` and `add`, so "show the process" gives a picture without a second step.

    python scripts/pfd_preview.py process.json --out OUTDIR --name NAME [--no-colour]

The engineering stays in NeqSim: this script fetches the pinned `devtools` once (about 12 MB,
sparse), runs `process-report --no-word` on the process JSON and copies the PFD sheet out.
The sheet is a DRAFT and carries the report's own "basis not confirmed" label.
The report reuses a configured or cached MCP runner through JPype when available. If the
runner is absent, the preview reports which Python wheel it falls back to.

Set NEQSIM_OFFLINE=1 to stop it fetching, NEQSIM_DEVTOOLS to use a checkout you already have,
and NEQSIM_PREVIEW=0 to turn the preview off in `library.py`.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from mcp_session import OfflineRunnerMissing, RELEASE, WHEEL_RELEASE, resolve_jar

SKILL = Path(__file__).resolve().parents[1]
REPO = "https://github.com/equinor/neqsim"
NEEDED = ("docx", "matplotlib", "fitz", "openpyxl", "yaml", "jpype")
PIP = "pip install python-docx matplotlib pymupdf openpyxl pyyaml JPype1"
# process-report accepts the jneqsim bridge. Bind it to the selected JAR in the
# report subprocess before any toolkit import can load classes from the wheel.
RUN_REPORT_ON_JAR = """\
import runpy
import sys
from types import ModuleType
import jpype

jpype.startJVM(classpath=[sys.argv[1]], convertStrings=False)
bridge = ModuleType("jneqsim")
bridge.neqsim = jpype.JPackage("neqsim")
sys.modules["jneqsim"] = bridge
sys.argv = sys.argv[2:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def pinned_revision():
    sources = json.loads((SKILL / "references" / "sources.json").read_text(encoding="utf-8"))
    return sources["neqsim"]


def cache_root():
    return Path(os.environ.get("NEQSIM_PLUGIN_CACHE", Path.home() / ".neqsim-plugin"))


def find_devtools():
    """Return (path to the folder that holds `devtools`, message). Fetches it once if needed."""
    given = os.environ.get("NEQSIM_DEVTOOLS")
    if given:
        root = Path(given)
        root = root.parent if root.name == "devtools" else root
        if (root / "devtools" / "neqsim_cli.py").exists():
            return root, None
        return None, f"NEQSIM_DEVTOOLS={given} has no devtools/neqsim_cli.py."
    revision = pinned_revision()
    root = cache_root() / f"devtools-{revision[:7]}"
    if (root / "devtools" / "neqsim_cli.py").exists():
        return root, None
    if os.environ.get("NEQSIM_OFFLINE") == "1":
        return None, "No preview: NEQSIM_OFFLINE=1 and the pinned devtools are not cached."
    root.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"}
    steps = [
        ["git", "init", "-q", "."],
        ["git", "remote", "add", "origin", REPO],
        ["git", "sparse-checkout", "init", "--cone"],
        ["git", "sparse-checkout", "set", "devtools"],
        ["git", "fetch", "--depth", "1", "--filter=blob:none", "origin", revision],
        ["git", "checkout", "-q", "FETCH_HEAD"],
    ]
    try:
        for step in steps:
            if step[:2] == ["git", "remote"] and (root / ".git" / "config").exists() \
                    and "origin" in (root / ".git" / "config").read_text(encoding="utf-8"):
                continue
            subprocess.run(step, cwd=root, env=env, check=True, capture_output=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as error:
        detail = getattr(error, "stderr", b"") or b""
        return None, "No preview: could not fetch the pinned devtools (" + (
            detail.decode("utf-8", "replace").strip()[-200:] or str(error)) + ")."
    if not (root / "devtools" / "neqsim_cli.py").exists():
        return None, "No preview: the pinned devtools did not contain neqsim_cli.py."
    return root, None


def missing_packages():
    import importlib.util
    return [m for m in NEEDED if importlib.util.find_spec(m) is None]


def preview_runtime():
    """Return the report command prefix and a concise runtime diagnostic."""
    try:
        jar = resolve_jar(allow_download=False)
    except OfflineRunnerMissing:
        try:
            wheel = version("neqsim")
        except PackageNotFoundError as error:
            raise RuntimeError("No cached MCP runner and no NeqSim Python wheel is installed.") from error
        relation = "the older " if wheel == WHEEL_RELEASE else "the "
        return [sys.executable], [
            f"Preview is using {relation}NeqSim Python wheel {wheel}. "
            f"MCP runner {RELEASE} is unavailable in the cache."
        ]
    return [sys.executable, "-c", RUN_REPORT_ON_JAR, str(jar)], [
        f"Preview runtime: {jar.name}."
    ]


def preview(process, out_dir, name, colour=True, timeout=900):
    """Make `<name>-pfd.png` and `<name>-pfd.svg` in out_dir. Returns (paths, [messages])."""
    if "process" not in process or "fluid" not in process:
        return [], []  # a dynamic wrapper or another shape: nothing to draw here
    missing = missing_packages()
    if missing:
        return [], [f"No preview: missing Python packages ({', '.join(missing)}). Run: {PIP}"]
    root, message = find_devtools()
    if message:
        return [], [message]
    try:
        command, notes = preview_runtime()
    except (OSError, RuntimeError, ValueError) as error:
        return [], [f"No preview: {error}"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in process.items() if k != "includeStreamSummary"}
    with tempfile.TemporaryDirectory() as scratch:
        source = Path(scratch) / (name + ".json")
        source.write_text(json.dumps(clean), encoding="utf-8")
        report = Path(scratch) / "report"
        command.extend(["devtools/neqsim_cli.py", "process-report", str(source),
                        "--out", str(report), "--no-word"])
        if colour:
            command.append("--colour")
        env = {**os.environ, "PYTHONPATH": "devtools"}
        try:
            done = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True,
                                  timeout=timeout)
        except (OSError, subprocess.SubprocessError) as error:
            return [], [f"No preview: process-report did not run ({error}).", *notes]
        previews = sorted((report / "diagrams" / "pfd" / "previews").glob("*.png"))
        sheets = sorted((report / "diagrams" / "pfd" / "sheets").glob("*.svg"))
        if not previews:
            tail = (done.stdout + done.stderr).strip().splitlines()[-3:]
            return [], ["No preview: process-report made no PFD sheet. " + " | ".join(tail), *notes]
        written = []
        many = len(previews) > 1
        for index, png in enumerate(previews, 1):
            suffix = f"-pfd-{index}" if many else "-pfd"
            target = out_dir / (name + suffix + ".png")
            shutil.copyfile(png, target)
            written.append(target)
        for index, svg in enumerate(sheets, 1):
            suffix = f"-pfd-{index}" if many else "-pfd"
            target = out_dir / (name + suffix + ".svg")
            shutil.copyfile(svg, target)
            written.append(target)
        line = next((ln for ln in done.stdout.splitlines() if ln.startswith("Validation:")), "")
        if line:
            notes.append(line)
        return written, notes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("process", help="a NeqSim process definition (fluid plus process)")
    parser.add_argument("--out", default="neqsim-library-out", help="folder for the picture")
    parser.add_argument("--name", help="file stem (default: the file name)")
    parser.add_argument("--no-colour", action="store_true", help="black and white streams")
    args = parser.parse_args(argv)
    path = Path(args.process)
    process = json.loads(path.read_text(encoding="utf-8"))
    files, notes = preview(process, args.out, args.name or path.stem, colour=not args.no_colour)
    for file in files:
        print(f"Preview: {file}")
    for note in notes:
        print(f"  note: {note}")
    return 0 if files else 1


if __name__ == "__main__":
    raise SystemExit(main())
