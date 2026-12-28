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
# Canonical identity of the reviewed public oil.yaml using pvt_data.identity.
INPUT_ID = "70b87d1f880bd39f8fd5a595b6c0e672a30ff640674c441df46a6a6c05234512"
STUDY = "PVT-SYNTHETIC-OIL-001"
STAGES = "import characterize simulate calibrate validate export report".split()
LEVEL = "NUMERICALLY VERIFIED - synthetic workflow/replay only"
RAW = f"inputs/{INPUT_ID}.raw.json"
DOCUMENTS = {
    RAW,
    "dataset/pvt_study.json",
    "dataset/report_input.json",
    "dataset/summary.json",
    "report/report_manifest.json",
    "report/figure_register.json",
    "validation/validation.json",
    "validation/e300_fresh_replay.json",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def decode(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate study field")
        return result

    value = json.loads(raw, object_pairs_hook=unique)
    # Also reject overflowing JSON exponents such as 1e999.
    json.dumps(value, allow_nan=False)
    return value


def canonical(value, **options):
    return json.dumps(value, sort_keys=True, allow_nan=False, **options).encode()


def read_evidence(output, expected_sha256):
    root = output.resolve()
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("Expected a regular study manifest")
    raw = manifest_path.read_bytes()
    checksum = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and checksum != expected_sha256.lower():
        raise ValueError("Study manifest SHA-256 mismatch")
    manifest = decode(raw)
    files = manifest["files"]
    if not isinstance(files, dict) or not files:
        raise ValueError("Incomplete oil study manifest")
    # The toolkit writes native separators. A Windows transfer must remain
    # verifiable on POSIX without allowing two names for the same file.
    files = {key.replace("\\", "/"): value for key, value in files.items()}
    if len(files) != len(manifest["files"]):
        raise ValueError("Duplicate study path")
    manifest["files"] = files
    docs = {}
    for name, expected in files.items():
        path = root / name
        if (
            not name
            or ":" in name
            or ".." in Path(name).parts
            or Path(name).as_posix() != name
            or Path(name).anchor
            or path.resolve() != path
            or not path.is_file()
            or not path.stat().st_size
        ):
            raise ValueError("Invalid study file path or empty file")
        # Parse only the exact bytes checked here. Saved models stay opaque.
        content = path.read_bytes() if name in DOCUMENTS else None
        actual = (
            hashlib.sha256(content).hexdigest() if content is not None else digest(path)
        )
        if actual != expected:
            raise ValueError(f"Study file mismatch: {name}")
        if content is not None:
            docs[name] = decode(content)
    required = (
        DOCUMENTS
        | {"models/final_fluid.e300"}
        | {f"report/{STUDY}.{ext}" for ext in ("pdf", "docx", "html")}
    )
    if not required.issubset(files):
        raise ValueError("Incomplete oil study manifest")
    return manifest, docs, checksum


def check_metrics(data, original):
    roles = {e["id"]: e["role"] for e in original["experiments"]}
    if len(data["metrics"]) != 6:
        raise ValueError("Expected six oil metrics")
    for source, obs, metric in zip(
        original["observations"], data["observations"], data["metrics"], strict=True
    ):
        residuals = obs["residuals"]
        if not (
            all(obs[key] == value for key, value in source.items())
            and metric["observation_id"] == source["id"]
            and obs["role"] == metric["role"] == roles[source["experiment_id"]]
            and all(
                metric[key] == source[key]
                for key in (
                    "unit",
                    "property",
                    "source_kind",
                    "acceptance_max_absolute_error",
                )
            )
            and metric["source_kind"] == "synthetic_reference"
            and metric["status"] == "PASS"
            and metric["count"] == len(residuals) == len(source["values"])
            and all(
                type(x) in (int, float) for x in residuals + obs["predicted_values"]
            )
            and residuals
            == [
                p - v
                for p, v in zip(obs["predicted_values"], source["values"], strict=True)
            ]
            and type(metric["max_absolute_error"]) in (int, float)
            and max(map(abs, residuals))
            == metric["max_absolute_error"]
            <= source["acceptance_max_absolute_error"]
        ):
            raise ValueError(f"Inconsistent synthetic metric: {source['id']}")


def check_study(manifest, docs, data, summary):
    validation = docs["validation/validation.json"]
    original = docs[RAW]
    if not (
        manifest["input_identity"]
        == data["input_identity"]
        == INPUT_ID
        == hashlib.sha256(canonical(original, separators=(",", ":"))).hexdigest()
        and manifest["code_identity"]
        == data["code_identity"]
        == data["software"]["engine_and_workflow_identity"]
        and manifest["completed_stages"]
        == data["completed_stages"]
        == summary["completed_stages"]
        == STAGES
        and data["study"] == original["study"]
        and data["samples"] == original["samples"]
        and summary["study_id"] == data["study"]["id"] == STUDY
        and data["study"]["synthetic"] is True
        and summary["status"] == data["status"] == validation["status"] == "PASS"
        and type(summary["failure_count"]) is int
        and summary["failure_count"] == 0
        and summary["experimental_validation"] == "NOT CLAIMED"
        and data["evidence_level"] == summary["evidence_level"] == LEVEL
        and data["characterization"]["mole_mass_status"] == "PASS"
        and data["characterization"]["settings"]["plus_fraction_model"] == "Pedersen"
        and data["qc"]
        and all(q["status"] == "PASS" for q in data["qc"])
        and data["consistency"]
        and all(c["status"] == "PASS" for c in data["consistency"])
        and all(f["status"] in ("PASS", "WARN") for f in data["findings"])
        and all(
            canonical(data[k]) == canonical(validation[k])
            for k in ("metrics", "consistency", "findings")
        )
    ):
        raise ValueError("Inconsistent synthetic study evidence")
    check_metrics(data, original)


def check_export(docs, data, summary):
    (export,) = data["exports"]
    (saved,) = summary["exports"]
    audit = docs["validation/e300_fresh_replay.json"]
    if not (
        saved["status"] == export["status"] == "PASS"
        and export["target_simulator_compatibility"] == "UNVERIFIED"
        and canonical(audit) == canonical(export["audit"])
        and audit["pressuresBara"] == [300.0, 100.0, 50.0]
        and audit["passed"] is True
        and audit["fresh_process"] is True
        and audit["differences"] == []
        and type(audit["process_exit_code"]) is int
        and audit["process_exit_code"] == 0
    ):
        raise ValueError("Inconsistent E300 replay")


def check_report(manifest, docs, data, summary):
    # The renderer receives a snapshot just before the final report stage.
    snapshot = docs["dataset/report_input.json"]
    report = docs["report/report_manifest.json"]
    figures = docs["report/figure_register.json"]
    before = {k: v for k, v in data.items() if k not in ("report", "timings")}
    before["completed_stages"] = STAGES[:-1]
    if not (
        canonical(before)
        == canonical({k: v for k, v in snapshot.items() if k != "timings"})
        and report == data["report"] == summary["report"]
        and report["dataset_sha256"]
        == hashlib.sha256(canonical(snapshot, ensure_ascii=False)).hexdigest()
        and report["physical_acceptance"] == "NOT INFERRED"
        and report["pdf_status"]["status"] == "GENERATED"
        and figures
        and figures == report["figures"]
        and all(
            f"report/figures/{f['id']}.{ext}" in manifest["files"]
            for f in figures
            for ext in ("svg", "png", "pdf")
        )
    ):
        raise ValueError("Inconsistent report snapshot or missing figures")


def verify(output, expected_sha256=None):
    """Check saved evidence without running code or opening serialized models."""
    manifest, docs, checksum = read_evidence(output, expected_sha256)
    data = docs["dataset/pvt_study.json"]
    summary = docs["dataset/summary.json"]
    check_study(manifest, docs, data, summary)
    check_export(docs, data, summary)
    check_report(manifest, docs, data, summary)
    return dict(
        evidence="Synthetic numerical replay only",
        files=len(manifest["files"]),
        holdout_metrics=sum(m["role"] == "validation" for m in data["metrics"]),
        export_pressures_bara=data["exports"][0]["audit"]["pressuresBara"],
        target_simulator=data["exports"][0]["target_simulator_compatibility"],
        findings=data["findings"],
        manifest_sha256=checksum,
        transfer_checked=expected_sha256 is not None,
    )


def review_fixture(study, prepare_lab_study):
    if study["study"]["synthetic"] is not True or study["study"]["id"] != STUDY:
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
    return prepare_lab_study(study, reference_basis="15 C", targets={})


def run(output):
    wheel = distribution("neqsim")
    if wheel.version != "3.32.0":
        raise ValueError("Expected the pinned NeqSim 3.32.0 wheel")
    jar = Path(wheel.locate_file("neqsim/lib/neqsim-3.32.0.jar"))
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

        study = load_study(toolkit / "examples/pvt_examples/oil.yaml")
        reviewed = review_fixture(study, prepare_lab_study)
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
    parser.add_argument(
        "--sha256", help="original manifest digest from a separate receipt"
    )
    args = parser.parse_args()
    if args.sha256 is not None and not args.verify:
        parser.error("--sha256 requires --verify")
    try:
        result = (
            verify(args.directory, args.sha256) if args.verify else run(args.directory)
        )
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        IndexError,
        RecursionError,
    ) as exc:
        parser.error(f"Oil study failed: {exc}")
    print(json.dumps(result, indent=2, allow_nan=False))
