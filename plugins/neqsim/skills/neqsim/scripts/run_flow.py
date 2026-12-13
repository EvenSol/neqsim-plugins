"""Run an explicitly selected local OPM Flow executable against a trusted project deck."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


def run(executable: Path, deck: Path, output: Path, timeout: int) -> dict:
    """Keep the original deck location for relative includes and isolate run output."""
    if timeout < 1:
        raise ValueError("Expected positive timeout in seconds")
    binary = executable.resolve(strict=True)
    case = deck.resolve(strict=True)
    if not binary.is_file() or not case.is_file() or case.suffix.lower() != ".data":
        raise ValueError("Specify a Flow executable and a .DATA file")
    folder = output.resolve()
    folder.mkdir(exist_ok=False)
    command = [str(binary), str(case), f"--output-dir={folder}"]
    with case.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    report = {
        "command": command,
        "deck_sha256": digest,
        "timeout_s": timeout,
        "status": "failed",
    }
    try:
        version = subprocess.run(
            [str(binary), "--version"],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        report["version"] = (version.stdout + version.stderr).strip()
        with (folder / "flow.log").open("xb") as log:
            result = subprocess.run(
                command,
                cwd=case.parent,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=False,
            )
        report["returncode"] = result.returncode
        if result.returncode == 0:
            report["status"] = "exited_zero_review_required"
    except subprocess.TimeoutExpired:
        report["status"] = "timeout"
        raise
    finally:
        (folder / "manifest.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flow", required=True, type=Path)
    parser.add_argument("--deck", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=3600)
    args = parser.parse_args()
    outcome = run(args.flow, args.deck, args.output, args.timeout)
    print(json.dumps(outcome))
    raise SystemExit(outcome["returncode"])
