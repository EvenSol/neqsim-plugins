"""Reproduce a blocked PVT intake using only the two bundled public ZIPs."""

import argparse
import hashlib
import json
from pathlib import Path
import secrets
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

DIST = Path(__file__).resolve().parents[1] / "dist"
SKILL = "neqsim-pseudocomponent-split-characterization"
REQUEST = "Characterize a contaminated PVT sample with Whitson gamma and prepare a fluid report"


def render(root, trial):
    """Run only the real intake gate. An unexpected result is a failed trial."""
    with ZipFile(DIST / "neqsim.zip") as session, ZipFile(
        DIST / "neqsim-public-packs.zip"
    ) as full:
        pins = json.loads(session.read("skills/neqsim/references/sources.json"))
        version = json.loads(session.read("plugin.json"))["version"]
        if pins != json.loads(full.read("sources.json")) or any(
            json.loads(full.read(f"{name}/plugin.json"))["version"] != version
            for name in ("neqsim", "neqsim-community")
        ):
            raise ValueError("Mismatched session and public packs")
        session.extractall(root / "session")
        full.extractall(root / "full")

    sys.path.insert(0, str(root / "session/skills/neqsim/scripts"))
    from orchestrate import plan
    from replay_water import validate_trial

    validate_trial(trial)
    steps = plan(REQUEST)
    if [step["id"] for step in steps] != ["pvt-agent", "fluid-characterization-agent"]:
        raise ValueError("Expected the two PVT specialists")
    if not any(skill["id"] == SKILL for skill in steps[1]["skills"]):
        raise ValueError("Missing assay workflow")
    sys.path[:0] = [
        str(root / "full/neqsim-community/skills" / SKILL / "src"),
        str(root / "full/neqsim/toolkit"),
    ]
    from pseudocomponent_split.study import prepare_lab_study, write_hold

    # A deliberately incomplete public intake. No supplied file becomes a solver input.
    study = {
        "study": {
            "title": f"Synthetic PVT intake / trial {trial}",
            "intended_use": "Whitson gamma intake demonstration only. No laboratory data.",
        },
        "samples": [
            {
                "id": "SYN-01",
                "type": "Synthetic bottle without contamination evidence",
                "source": f"Plugin {version} / "
                + " / ".join(f"{k} {v}" for k, v in sorted(pins.items())),
            }
        ],
        "fluid": {"characterization": {"plus_fraction_model": "Whitson Gamma Model"}},
    }
    try:
        prepare_lab_study(study, reference_basis="15 C", targets={})
    except ValueError as exc:
        if str(exc) != "Hold SYN-01: unresolved contamination review":
            raise
        report = root / "sample_review.html"
        write_hold(report, study, str(exc))
        # Canonical line endings keep Windows and Linux trials comparable.
        raw = report.read_text(encoding="utf-8").encode("utf-8")
        if not all(
            marker in raw for marker in (b"HOLD", trial.encode(), str(exc).encode())
        ):
            raise ValueError("Incomplete hold report")
        return raw, steps, str(exc)
    raise ValueError("Unreviewed synthetic sample unexpectedly passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--new-trial", action="store_true")
    mode.add_argument("--capture", type=Path)
    mode.add_argument("--verify", type=Path)
    parser.add_argument("--trial")
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if args.new_trial:
        if args.trial is not None or args.sha256 is not None:
            parser.error("Generate a new trial separately")
        print(secrets.token_hex(16))
        return
    if not args.trial:
        parser.error("Supply the evaluator's --trial ID")
    if args.verify and not args.sha256:
        parser.error("Verification requires the original --sha256 digest")
    if args.capture and args.sha256 is not None:
        parser.error("--sha256 requires --verify")
    if args.verify:
        # Compare opaque bytes only. Never open the received HTML in a browser.
        with args.verify.open("rb") as file:
            received = file.read(65537)
        if (
            len(received) > 65536
            or hashlib.sha256(received).hexdigest() != args.sha256.lower()
        ):
            raise ValueError("Oversized report or SHA-256 mismatch")
    with TemporaryDirectory() as folder:
        raw, steps, reason = render(Path(folder), args.trial)
    if args.verify:
        if received != raw:
            raise ValueError(
                "Report differs from the requested trial or pinned workflow"
            )
    else:
        with args.capture.open("xb") as file:
            file.write(raw)
    print(
        json.dumps(
            {
                "operation": "verified" if args.verify else "captured",
                "disposition": "HOLD",
                "reason": reason,
                "model_issued": False,
                "trial": args.trial,
                "transfer_checked": bool(args.verify),
                "trial_checked": bool(args.verify),
                "artifact_sha256": hashlib.sha256(raw).hexdigest(),
                "workflow": steps,
            },
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except FileExistsError:
        sys.exit("PVT trial failed: output already exists")
    except (OSError, ValueError, KeyError, ImportError) as error:
        sys.exit(f"PVT trial failed: {error}")
