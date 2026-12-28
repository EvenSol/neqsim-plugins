"""Check public PVT discovery and the sample gate in the extracted packages."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPECIALIST = "fluid-characterization-agent"
SPLIT = "neqsim-pseudocomponent-split-characterization"


class PVTIntake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        root = Path(folder.name)
        for name in ("neqsim", "neqsim-public-packs"):
            with ZipFile(ROOT / "dist" / f"{name}.zip") as archive:
                archive.extractall(root / name)
        cls.skill = root / "neqsim/skills/neqsim"
        full = root / "neqsim-public-packs"
        cls.community = full / "neqsim-community"
        cls.toolkit = full / "neqsim/toolkit"
        cls.src = cls.community / "skills" / SPLIT / "src"
        cls.pins = json.loads((full / "sources.json").read_text())

    def command(self, script, *args):
        return [sys.executable, "-I", "-S", self.skill / "scripts" / script, *args]

    def plan(self, text):
        return json.loads(
            subprocess.check_output(self.command("orchestrate.py", "--plan", text))
        )

    def test_discovery_and_native_agents(self):
        for method in ("Whitson", "Pedersen"):
            rows = subprocess.check_output(
                self.command(
                    "catalog.py",
                    method,
                    "--kind",
                    "agent",
                    "--source",
                    "community",
                    "--details",
                ),
                text=True,
            )
            found = {row["id"]: row for row in map(json.loads, rows.splitlines())}
            for name in ("pvt-agent", SPECIALIST):
                self.assertIn(self.pins["neqsim-community-agents"], found[name]["url"])
                for path in (
                    f"agents/{name}.md",
                    f"com.github.copilot/agents/{name}.agent.md",
                ):
                    content = (self.community / path).read_text(encoding="utf-8")
                    self.assertIn(method, content)
                    self.assertIn(SPLIT if name == SPECIALIST else SPECIALIST, content)

    def test_handoff_and_no_substitution(self):
        for request, status in (
            (
                "Characterize a contaminated PVT sample with Whitson and prepare a fluid report",
                "sample_review_required",
            ),
            (
                "Compare Pedersen and Whitson gamma for this plus fraction",
                "sample_review_required",
            ),
            ("PVT report from separator tests", "method_required"),
            ("Pedersen well-fluid characterisation", "sample_review_required"),
        ):
            with self.subTest(request=request):
                first, second = self.plan(request)
                self.assertEqual(first["id"], "pvt-agent")
                self.assertEqual(second["id"], SPECIALIST)
                self.assertEqual(second["requires"], [first["id"]])
                intake = second["intake"]
                self.assertEqual(intake["status"], status)
                self.assertEqual(
                    intake["qualified_plus_fraction_methods"],
                    ["Pedersen", "Whitson Gamma Model"],
                )
                # Whitson has no default shape or lower molar mass in the toolkit.
                self.assertEqual(
                    intake.get("method_inputs_required"),
                    ["gamma_alpha", "gamma_eta_g_mol"]
                    if "Whitson" in intake["requested_methods"]
                    else None,
                )
                skill = next(s for s in second["skills"] if s["id"] == SPLIT)
                self.assertEqual(
                    skill["revision"], self.pins["neqsim-community-skills"]
                )
        self.assertEqual(
            [
                item["id"]
                for item in self.plan("Flash and report both phase compositions")
            ],
            ["pvt-agent"],
        )
        self.assertNotIn(
            SPECIALIST,
            [item["id"] for item in self.plan("Characterize compressor performance")],
        )

    def test_unreviewed_sample_produces_only_a_hold_report(self):
        study = yaml.safe_load(
            (self.toolkit / "examples/pvt_examples/oil.yaml").read_text(encoding="utf-8")
        )
        study["bulk_assay"] = {"reference_basis": "15 C", "targets": {}}
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "synthetic.json"
            source.write_text(json.dumps(study), encoding="utf-8")
            output = Path(tmp) / "disposition"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pseudocomponent_split.study",
                    source,
                    "--out",
                    output,
                ],
                env={
                    **os.environ,
                    "PYTHONPATH": os.pathsep.join(map(str, (self.src, self.toolkit))),
                    "NEQSIM_OFFLINE": "1",
                },
                cwd=tmp,
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertNotEqual(result.returncode, 0)
            report = output / "sample_review.html"
            self.assertEqual(list(output.iterdir()), [report])
            self.assertIn(
                "unresolved contamination review", report.read_text(encoding="utf-8")
            )

    def test_portable_hold_transfer(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with ZipFile(ROOT / "dist/neqsim-gas-water-study.zip") as kit:
                kit.extractall(root)

            def trial(*args, error=None):
                result = subprocess.run(
                    [sys.executable, "-I", "-S", "benchmarks/pvt_hold.py", *args],
                    cwd=root,
                    env={
                        **os.environ,
                        "NEQSIM_OFFLINE": "1",
                        "PATH": "",
                        "NEQSIM_MCP_JAR": "missing.jar",
                    },
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if error:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(result.stdout)
                    self.assertIn(error, result.stderr)
                    return
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout.strip()

            token = trial("--new-trial")
            folder = root / "delivery"
            folder.mkdir()
            report = folder / "review.html"
            capture = ["--capture", report, "--trial", token]
            ticket = json.loads(trial(*capture))
            self.assertEqual(list(folder.iterdir()), [report])
            self.assertFalse(ticket["trial_checked"])
            self.assertEqual(ticket["disposition"], "HOLD")
            self.assertFalse(ticket["model_issued"])
            self.assertEqual(
                [s["id"] for s in ticket["workflow"]], ["pvt-agent", SPECIALIST]
            )
            # The hold comes from the unreviewed sample, not from the method.
            self.assertEqual(
                ticket["workflow"][1]["intake"]["status"],
                "sample_review_required",
            )
            raw = report.read_bytes()
            self.assertIn(b"unresolved contamination review", raw)
            self.assertIn(token.encode(), raw)
            for pin in self.pins.values():
                self.assertIn(pin.encode(), raw)
            trial(*capture, error="output already exists")
            self.assertEqual(raw, report.read_bytes())
            moved = root / "downloaded.html"
            report.rename(moved)
            proof = ["--sha256", ticket["artifact_sha256"]]
            verify = ["--verify", moved, "--trial", token]
            checked = json.loads(trial(*verify, *proof))
            self.assertEqual(checked["disposition"], "HOLD")
            self.assertFalse(checked["model_issued"])
            self.assertTrue(checked["trial_checked"] and checked["transfer_checked"])
            self.assertEqual(checked["artifact_sha256"], ticket["artifact_sha256"])
            trial(*verify, error="requires the original")
            trial(
                "--verify",
                moved,
                "--trial",
                trial("--new-trial"),
                *proof,
                error="differs",
            )
            trial(
                "--verify",
                moved,
                "--trial",
                "private-label",
                *proof,
                error="public trial ID",
            )
            changed = raw.replace(b"HOLD", b"PASS")
            moved.write_bytes(changed)
            trial(*verify, *proof, error="SHA-256 mismatch")
            trial(
                *verify,
                "--sha256",
                hashlib.sha256(changed).hexdigest(),
                error="differs",
            )

            # Session and full archives must agree before the gate can be trusted.
            path = root / "dist/neqsim.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("plugin.json", json.dumps({"version": "wrong"}))
                archive.writestr(
                    "skills/neqsim/references/sources.json", json.dumps(self.pins)
                )
            trial(*capture, error="Mismatched session")
            self.assertFalse(report.exists())

    def test_report_verifier_rejects_missing_or_modified_files(self):
        sys.path.insert(0, str(ROOT / "benchmarks"))
        self.addCleanup(sys.path.remove, str(ROOT / "benchmarks"))
        from pvt_package import verify

        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "manifest.json"
            manifest.write_text('{"files": {}}')
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                verify(root)
            files = {}
            for name in (
                "models/final_fluid.e300",
                "validation/validation.json",
                "dataset/pvt_study.json",
                "report/PVT-SYNTHETIC-OIL-001.pdf",
                "report/PVT-SYNTHETIC-OIL-001.docx",
                "report/PVT-SYNTHETIC-OIL-001.html",
            ):
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"changed")
                files[name] = "0" * 64
            manifest.write_text(json.dumps({"files": files}))
            with self.assertRaisesRegex(ValueError, "Study file mismatch"):
                verify(root)

    def test_report_receipt_and_rehashed_contradictions(self):
        # Minimal structural fixture for the reader. No simulated solver run.
        for path in (self.src, self.toolkit, ROOT / "benchmarks"):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        import pvt_package as package
        from pseudocomponent_split import prepare_lab_study

        original = package.review_fixture(
            yaml.safe_load(
                (self.toolkit / "examples/pvt_examples/oil.yaml").read_text(encoding="utf-8")
            ),
            prepare_lab_study,
        )
        roles = {e["id"]: e["role"] for e in original["experiments"]}
        observations, metrics = [], []
        for obs in original["observations"]:
            role = roles[obs["experiment_id"]]
            count = len(obs["values"])
            observations.append(
                dict(
                    obs,
                    role=role,
                    predicted_values=obs["values"],
                    residuals=[0] * count,
                )
            )
            metrics.append(
                dict(
                    observation_id=obs["id"],
                    role=role,
                    count=count,
                    max_absolute_error=0,
                    status="PASS",
                    **{
                        k: obs[k]
                        for k in (
                            "unit",
                            "property",
                            "source_kind",
                            "acceptance_max_absolute_error",
                        )
                    },
                )
            )
        audit = dict(
            pressuresBara=[300, 100, 50],
            passed=True,
            fresh_process=True,
            process_exit_code=0,
            differences=[],
        )
        validation = dict(
            metrics=metrics,
            findings=[],
            consistency=[dict(status="PASS")],
            status="PASS",
        )
        common = dict(
            completed_stages=package.STAGES,
            input_identity=package.INPUT_ID,
            code_identity="a" * 64,
        )
        data = dict(
            **common,
            **validation,
            study=original["study"],
            samples=original["samples"],
            software=dict(engine_and_workflow_identity=common["code_identity"]),
            observations=observations,
            evidence_level=package.LEVEL,
            qc=[dict(status="PASS")],
            characterization=dict(
                mole_mass_status="PASS", settings=dict(plus_fraction_model="Pedersen")
            ),
            exports=[
                dict(
                    audit=audit,
                    status="PASS",
                    target_simulator_compatibility="UNVERIFIED",
                )
            ],
        )
        snapshot = dict(data, completed_stages=package.STAGES[:-1])
        report = dict(
            figures=[dict(id="test")],
            physical_acceptance="NOT INFERRED",
            pdf_status=dict(status="GENERATED"),
            dataset_sha256=hashlib.sha256(
                json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest(),
        )
        data["report"] = report
        summary = dict(
            status="PASS",
            failure_count=0,
            study_id=package.STUDY,
            completed_stages=package.STAGES,
            evidence_level=package.LEVEL,
            experimental_validation="NOT CLAIMED",
            exports=[dict(status="PASS")],
            report=report,
        )
        docs = {
            package.RAW: original,
            "dataset/pvt_study.json": data,
            "dataset/summary.json": summary,
            "dataset/report_input.json": snapshot,
            "report/report_manifest.json": report,
            "report/figure_register.json": report["figures"],
            "validation/validation.json": validation,
            "validation/e300_fresh_replay.json": audit,
        }
        with TemporaryDirectory() as folder:
            root = Path(folder)

            def write():
                files = {}
                for name in [
                    *docs,
                    "models/final_fluid.e300",
                    *(
                        f"report/{package.STUDY}.{ext}"
                        for ext in ("pdf", "html", "docx")
                    ),
                    *(f"report/figures/test.{ext}" for ext in ("svg", "png", "pdf")),
                ]:
                    path = root / name
                    path.parent.mkdir(exist_ok=True)
                    raw = json.dumps(docs[name]).encode() if name in docs else b"test"
                    path.write_bytes(raw)
                    files[name] = hashlib.sha256(raw).hexdigest()
                raw = json.dumps(dict(common, files=files)).encode()
                (root / "manifest.json").write_bytes(raw)
                return hashlib.sha256(raw).hexdigest()

            receipt = write()
            self.assertFalse(package.verify(root)["transfer_checked"])
            self.assertTrue(package.verify(root, receipt)["transfer_checked"])
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                package.verify(root, "0" * 64)
            # Windows separators are portable. Ambiguous paths and a missing
            # registered figure must still fail after the manifest is rewritten.
            manifest = root / "manifest.json"
            changed = json.loads(manifest.read_bytes())
            files = changed["files"]
            changed["files"] = {k.replace("/", "\\"): v for k, v in files.items()}
            manifest.write_text(json.dumps(changed))
            self.assertEqual(package.verify(root)["holdout_metrics"], 5)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                package.verify(root, receipt)
            changed["files"].update(files)
            manifest.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "Duplicate study path"):
                package.verify(root)
            changed["files"] = files
            del files["report/figures/test.svg"]
            manifest.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "missing figures"):
                package.verify(root)
            for record, key, value, reason in (
                (data, "status", "FAIL", "study"),
                (summary, "experimental_validation", "CLAIMED", "study"),
                (common, "code_identity", "b" * 64, "study"),
                (snapshot, "status", "FAIL", "snapshot"),
                (report, "dataset_sha256", "0" * 64, "snapshot"),
                (metrics[1], "max_absolute_error", 100, "metric"),
                (metrics[1], "observation_id", metrics[2]["observation_id"], "metric"),
                (metrics[1], "role", "calibration", "metric"),
                (
                    data["exports"][0],
                    "target_simulator_compatibility",
                    "VALIDATED",
                    "E300",
                ),
                (audit, "process_exit_code", False, "E300"),
            ):
                with self.subTest(field=key):
                    old = record[key]
                    record[key] = value
                    changed = write()
                    with self.assertRaisesRegex(ValueError, reason):
                        package.verify(root, changed)
                    record[key] = old
            for raw in (
                b'{"status":"FAIL","status":"PASS"}',
                b'{"value":1e999}',
                b'{"value":NaN}',
            ):
                with self.assertRaises(ValueError):
                    package.decode(raw)

    def test_assay_gate_in_packaged_toolkit(self):
        # Import both packages from the distribution. No mock engine or lab data.
        for path in (self.src, self.toolkit):
            sys.path.insert(0, str(path))
            self.addCleanup(sys.path.remove, str(path))
        import pvt_data
        import pseudocomponent_split as split

        self.assertTrue(Path(pvt_data.__file__).is_relative_to(self.toolkit))
        self.assertTrue(Path(split.__file__).is_relative_to(self.src))
        study = yaml.safe_load(
            (self.toolkit / "examples/pvt_examples/oil.yaml").read_text(encoding="utf-8")
        )

        def prepare():
            return split.prepare_lab_study(study, reference_basis="15 C", targets={})

        with self.assertRaisesRegex(ValueError, "unresolved contamination"):
            prepare()
        sample = study["samples"][0]
        sample["contamination_review"] = dict(
            disposition="reviewed_correction", evidence="synthetic", reviewer="test"
        )
        with self.assertRaisesRegex(ValueError, "correction_record"):
            prepare()
        sample["contamination_review"]["disposition"] = "clean"
        sample["assay_review"] = "Simulation only, synthetic composition"
        reviewed = prepare()
        audit = reviewed["samples"][0]["heavy_end_audit"]
        # Synthetic C7 through C10+ mole fractions sum to 0.27.
        self.assertAlmostEqual(audit["calculated"]["mole_fraction"], 0.27)
        self.assertTrue(audit["requires_review"])
        self.assertNotIn("heavy_end_audit", sample)
        # The 3.32.0 toolkit accepts Whitson gamma with both parameters
        # stated. A model name alone, or another model, stays on hold.
        settings = study["fluid"]["characterization"]
        settings["plus_fraction_model"] = "Whitson Gamma Model"
        with self.assertRaises(ValueError):
            prepare()
        settings.update(gamma_alpha=1.2, gamma_eta_g_mol=125)
        gamma = prepare()["fluid"]["characterization"]
        self.assertEqual(gamma["plus_fraction_model"], "Whitson Gamma Model")
        self.assertEqual((gamma["gamma_alpha"], gamma["gamma_eta_g_mol"]), (1.2, 125))
        settings["plus_fraction_model"] = "Screening split"
        with self.assertRaises(ValueError):
            prepare()


if __name__ == "__main__":
    unittest.main()
