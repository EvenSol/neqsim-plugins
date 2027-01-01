"""Verify exact identity, dependency order and availability in both public ZIPs."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class WorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        with ZipFile(ROOT / "dist/neqsim.zip") as archive:
            archive.extractall(temp.name)
        cls.skill = Path(temp.name) / "skills/neqsim"
        cls.refs = cls.skill / "references"
        sys.path.insert(0, str(cls.skill / "scripts"))
        cls.addClassCleanup(sys.path.remove, str(cls.skill / "scripts"))
        import workflow_registry

        cls.module = workflow_registry

    def setUp(self):
        self.registry = self.module.Registry(self.refs)

    def test_study_workflows_resolve_from_community_pin(self):
        for name in (
            "neqsim-flowsheet-optimization",
            "neqsim-gor-rate-sweep",
            "neqsim-debottlenecking-options",
            "neqsim-export-product-check",
            "neqsim-screening-plot-plan",
            "neqsim-lab-report-to-e300",
            "neqsim-flowline-solids-study",
            "neqsim-water-mixing-scale-study",
            "neqsim-process-model-lifecycle",
        ):
            with self.subTest(name=name):
                repo = self.module.SKILLS
                item = self.registry.resolve(repo, "skill", name)["workflow"]
                self.assertEqual(item["revision"], self.registry.pins[repo])
                self.assertTrue(item["path"].endswith(f"/{name}/SKILL.md"))
                details = self.registry.metadata[repo + "/" + item["path"]]
                self.assertTrue(details["description"])

    def test_plant_design_requires_the_pinned_core_layout_study(self):
        root = (self.module.AGENTS, "agent", "process-plant-3d-design-agent")
        layout = "neqsim-plant-layout-study"
        design = "neqsim-process-plant-3d-design"
        required = self.registry.resolve(*root)["required_skills"]
        self.assertEqual(
            {(item["repo"], item["id"]) for item in required},
            {(self.module.SKILLS, design), (self.module.CORE, layout)},
        )
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as bundle:
            agent = bundle.read(f"neqsim-community/agents/{root[2]}.md").decode()
            self.assertRegex(agent, rf"(?m)^Required NeqSim skills: .*\b{layout}\b")
            self.assertIn(
                f"neqsim-community/skills/{design}/examples/move_compressor.py",
                bundle.namelist(),
            )

        # A future community namesake must not mask a missing core checkout.
        key = (self.module.CORE, "skill", layout)
        community = self.registry.index[self.module.SKILLS, "skill", design]
        self.registry.index[self.module.SKILLS, "skill", layout] = {
            **community,
            "id": layout,
        }
        self.assertEqual(self.registry.resolve(*root)["required_skills"], required)
        del self.registry.index[key]
        with self.assertRaisesRegex(ValueError, f"Missing skill: neqsim/{layout}"):
            self.registry.resolve(*root)

    def test_gas_treatment_water_spec_handoff(self):
        """Exercise the agent's metric instruction against the shipped skill."""
        agent = "gas-treatment-agent"
        skill = "neqsim-water-dewpoint-dehydration-screening"
        plan = self.registry.resolve(self.module.AGENTS, "agent", agent)
        self.assertIn(
            (self.module.SKILLS, skill, self.registry.pins[self.module.SKILLS]),
            [(s["repo"], s["id"], s["revision"]) for s in plan["required_skills"]],
        )
        pack = ROOT / "dist/neqsim-public-packs.zip"
        with ZipFile(pack) as bundle:
            for path in (
                f"agents/{agent}.md",
                f"com.github.copilot/agents/{agent}.agent.md",
            ):
                with self.subTest(path=path):
                    instructions = bundle.read("neqsim-community/" + path).decode()
                    self.assertIn('water_spec_unit="mg/Sm3"', instructions)
                    self.assertIn("standard conditions", instructions)

        # Import from the archive only. A developer checkout or installed
        # distribution could otherwise hide a stale or incomplete package.
        probe = """
import sys
sys.path.insert(0, sys.argv[1])
from water_dewpoint_dehydration_screening import WaterDewpointModel

model = WaterDewpointModel()
case = dict(pressure=70.0, temperature=293.15)
metric = model.evaluate(**case, water_spec=32, water_spec_unit="mg/Sm3")
field = model.evaluate(**case, water_spec=32 / 16.05)
assert metric.dehydration_required and field.dehydration_required
assert metric.water_spec_mg_sm3 == 32
assert abs(metric.spec_ratio - field.spec_ratio) < 0.01
ambiguous = model.evaluate(**case, water_spec=32)
assert ambiguous.dehydration_warning == "watch" and ambiguous.warnings
try:
    model.evaluate(**case, water_spec=32, water_spec_unit="ppm")
except ValueError as exc:
    assert "water_spec_unit" in str(exc)
else:
    raise AssertionError("An unsupported water specification unit was accepted")
"""
        subprocess.run(
            [sys.executable, "-I", "-S", "-c", probe,
             str(pack / "neqsim-community/skills" / skill / "src")],
            check=True,
        )

    def test_public_catalog_closure(self):
        with ZipFile(ROOT / "dist/neqsim-public-packs.zip") as bundle:
            self.assertEqual(
                self.registry.pins, json.loads(bundle.read("sources.json"))
            )
            members = set(bundle.namelist())
            withheld = json.loads(bundle.read("unavailable-agents.json"))
        consumed = set()
        for identity, row in self.registry.index.items():
            repo, kind, name = identity
            folder = "neqsim" if repo == "neqsim" else "neqsim-community"
            location = (
                f"agents/{name}.md" if kind == "agent" else f"skills/{name}/SKILL.md"
            )
            if repo == self.module.AGENTS and name in withheld:
                with self.assertRaises(ValueError):
                    self.registry.resolve(*identity)
                self.assertNotIn(f"{folder}/{location}", members)
                continue
            self.assertIn(f"{folder}/{location}", members)
            result = self.registry.resolve(*identity, revision=self.registry.pins[repo])
            selected = result["workflow"]
            self.assertEqual(selected["path"], row["path"])
            details = self.registry.metadata[repo + "/" + row["path"]]
            for item in [selected, *result["required_skills"]]:
                metadata = self.registry.metadata[item["repo"] + "/" + item["path"]]
                self.assertEqual(
                    item["calculation_basis"], metadata.get("calculation_basis")
                )
            for child in details.get("required_skills", []):
                if (
                    repo != "neqsim"
                    and self.module.required_repo(row, child) == "neqsim"
                ):
                    consumed.add((repo, name, child))
        self.assertEqual(
            consumed,
            {
                (repo, name, dep)
                for (repo, name), deps in self.module.CORE_REQUIREMENTS.items()
                for dep in deps
            },
        )

    def test_no_fallback_when_community_copy_disappears(self):
        name = "neqsim-compressor-antisurge-recycle"
        root = (self.module.AGENTS, "agent", "compressor-antisurge-agent")
        selected = self.registry.resolve(*root)["required_skills"]
        self.assertIn(
            (self.module.SKILLS, name), {(s["repo"], s["id"]) for s in selected}
        )
        del self.registry.index[self.module.SKILLS, "skill", name]
        self.assertIn(("neqsim", "skill", name), self.registry.index)
        with self.assertRaisesRegex(ValueError, "Missing skill"):
            self.registry.resolve(*root)

    def test_planner_does_not_substitute_a_different_publisher(self):
        import orchestrate

        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "sources.json").write_bytes(
                (self.refs / "sources.json").read_bytes()
            )
            meta = self.registry.metadata
            key = "neqsim-community-agents/agents/pvt-agent/AGENT.md"
            name = "neqsim-forward-separator-train"
            meta[key]["required_skills"] = [name]
            (root / "workflows.json").write_text(json.dumps(meta), encoding="utf-8")
            catalog = (self.refs / "catalog.tsv").read_text(encoding="utf-8")
            (root / "catalog.tsv").write_text(catalog, encoding="utf-8")
            selected = orchestrate.plan("phase flash", root)[0]["skills"]
            self.assertEqual(
                selected[0]["revision"], self.registry.pins[self.module.SKILLS]
            )
            self.assertEqual(selected[0]["calculation_basis"], "neqsim-java")
            remaining = [
                line
                for line in catalog.splitlines(True)
                if not line.startswith(f"skill\t{name}\t{self.module.SKILLS}\t")
            ]
            (root / "catalog.tsv").write_text("".join(remaining), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Missing skill"):
                orchestrate.plan("phase flash", root)

    def test_nested_requirements_use_the_declaring_owner(self):
        name = "neqsim-integrated-well-planning"
        key = (self.module.SKILLS, "skill", name)
        root = self.registry.index[key]
        # A new namesake must not shadow an explicitly required core skill.
        child = "neqsim-agent-handoff"
        self.registry.index[self.module.SKILLS, "skill", child] = {**root, "id": child}
        result = self.registry.resolve(*key)["required_skills"]
        self.assertEqual(result[-1]["repo"], "neqsim")
        self.assertEqual(result[-1]["id"], child)
        core = self.registry.index["neqsim", "skill", child]
        details = self.registry.metadata["neqsim/" + core["path"]]
        shared = "neqsim-forward-separator-train"
        details["required_skills"] = [shared, shared]
        skills = self.registry.resolve(*key)["required_skills"]
        self.assertEqual(
            [(s["repo"], s["id"]) for s in skills if s["id"] == shared],
            [("neqsim", shared)],
        )
        self.assertEqual(skills[-2]["id"], shared)
        details["required_skills"] = [child]
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            self.registry.resolve(*key)

    def test_exact_cli(self):
        command = [
            sys.executable,
            "-I",
            "-S",
            str(self.skill / "scripts/catalog.py"),
            "--resolve",
        ]
        name = "neqsim-forward-separator-train"
        for source, repo in (("core", "neqsim"), ("community", self.module.SKILLS)):
            args = [
                name,
                "--kind",
                "skill",
                "--source",
                source,
                "--basis",
                "neqsim-java",
            ]
            pin = self.registry.pins[repo]
            result = json.loads(
                subprocess.check_output([*command, *args, "--revision", pin])
            )
            self.assertEqual(result["workflow"]["repo"], repo)
            self.assertEqual(result["workflow"]["calculation_basis"], "neqsim-java")
            self.assertIn("/blob/" + pin + "/", result["workflow"]["url"])
        for bad in (
            [name, "--kind", "skill"],
            [*args[:-1], "screening"],
            [*args, "--revision", "0" * 40],
            ["separator", *args[1:]],
            [name, "--kind", "agent", "--source", "community"],
        ):
            failed = subprocess.run([*command, *bad], capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertFalse(failed.stdout)

    def test_duplicate_catalog_entry_rejected(self):
        with TemporaryDirectory() as folder:
            temp = Path(folder)
            for name in ("sources.json", "workflows.json", "catalog.tsv"):
                (temp / name).write_bytes((self.refs / name).read_bytes())
            catalog = temp / "catalog.tsv"
            data = catalog.read_text(encoding="utf-8")
            catalog.write_text(data + data.splitlines()[1] + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                self.module.Registry(temp)


if __name__ == "__main__":
    unittest.main()
