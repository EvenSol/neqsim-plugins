"""Reproduce the synthetic oil report using matching public plugin ZIPs."""

import argparse
import hashlib
from importlib.metadata import distribution
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SKILL = "neqsim-pseudocomponent-split-characterization"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(output):
    """Check local file integrity and evidence scope without loading saved models."""
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    files = manifest["files"]
    required = {
        "dataset/pvt_study.json",
        "validation/validation.json",
        "models/final_fluid.e300",
    }
    required.update(
        f"report/PVT-SYNTHETIC-OIL-001.{ext}" for ext in ("pdf", "docx", "html")
    )
    if not required.issubset(files):
        raise ValueError("Incomplete oil study manifest")
    for name, expected in files.items():
        path = (output / name).resolve()
        if not path.is_relative_to(output.resolve()) or digest(path) != expected:
            raise ValueError(f"Study file mismatch: {name}")
    data = json.loads((output / "dataset/pvt_study.json").read_text(encoding="utf-8"))
    validation = json.loads(
        (output / "validation/validation.json").read_text(encoding="utf-8")
    )
    (export,) = data["exports"]
    metrics = validation["metrics"]
    if not (
        data["study"]["synthetic"] is True
        and validation["status"] == "PASS"
        and data["characterization"]["mole_mass_status"] == "PASS"
        and len(metrics) == 6
        and sum(m["role"] == "validation" for m in metrics) == 5
        and sum(m["role"] == "calibration" for m in metrics) == 1
        and export["status"] == "PASS"
        and export["audit"]["pressuresBara"] == [300.0, 100.0, 50.0]
        and all(
            m["source_kind"] == "synthetic_reference" and m["status"] == "PASS"
            for m in metrics
        )
        and export["audit"]["passed"] is True
        and export["audit"]["fresh_process"] is True
        and export["audit"]["process_exit_code"] == 0
    ):
        raise ValueError("Incomplete synthetic study or E300 replay")
    return dict(
        evidence="Synthetic numerical replay only",
        files=len(files),
        holdout_metrics=sum(m["role"] == "validation" for m in metrics),
        export_pressures_bara=export["audit"]["pressuresBara"],
        target_simulator=export["target_simulator_compatibility"],
        findings=validation["findings"],
        manifest_sha256=digest(output / "manifest.json"),
    )


def run(output):
    wheel = distribution("neqsim")
    if wheel.version != "3.31.0":
        raise ValueError("Expected the pinned NeqSim 3.31.0 wheel")
    jar = Path(wheel.locate_file("neqsim/lib/neqsim-3.31.0.jar"))
    with TemporaryDirectory() as tmp:
        pack = Path(tmp)
        with ZipFile(ROOT / "dist/neqsim.zip") as session, ZipFile(
            ROOT / "dist/neqsim-public-packs.zip"
        ) as full:
            pins = json.loads(session.read("skills/neqsim/references/sources.json"))
            if pins != json.loads(full.read("sources.json")):
                raise ValueError("Session and full pack pins differ")
            full.extractall(pack)
        toolkit = pack / "neqsim/toolkit"
        src = pack / "neqsim-community/skills" / SKILL / "src"
        sys.path[:0] = [str(src), str(toolkit)]
        from pseudocomponent_split import prepare_lab_study
        from pvt_study import load_study, run_pipeline

        study = load_study(toolkit / "pvt_examples/oil.yaml")
        if (
            study["study"]["synthetic"] is not True
            or study["study"]["id"] != "PVT-SYNTHETIC-OIL-001"
        ):
            raise ValueError("Expected the bundled synthetic oil example")
        (sample,) = study["samples"]
        if sample["synthetic"] is not True:
            raise ValueError("Expected a synthetic sample")
        sample.update(
            contamination_review=dict(
                disposition="clean",
                evidence="Synthetic fixture with no physical bottle",
                reviewer="software test",
            ),
            assay_review="Synthetic reference only. No independent bulk assay supplied.",
        )
        reviewed = prepare_lab_study(study, reference_basis="15 C", targets={})
        output.mkdir(parents=True, exist_ok=False)
        summary = run_pipeline(reviewed, output, strict=True)
        data = json.loads(
            (output / "dataset/pvt_study.json").read_text(encoding="utf-8")
        )
        if summary["status"] != "PASS" or data["software"][
            "loaded_runtime_sha256"
        ] != digest(jar):
            raise ValueError(
                "Study status or loaded engine differs from the pinned wheel"
            )
        return {**verify(output), "pins": pins}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument(
        "--verify",
        action="store_true",
        help="only recheck the local manifest and numerical evidence",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            (verify if args.verify else run)(args.directory), indent=2, allow_nan=False
        )
    )
