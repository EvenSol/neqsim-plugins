"""Routing, reading and receipts for the pinned agents and skills (offline, hermetic)."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class Routing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        archive = ROOT / "dist/neqsim.zip"
        if archive.exists():
            with ZipFile(archive) as bundle:
                bundle.extractall(temp.name)
            cls.skill = Path(temp.name) / "skills/neqsim"
        else:
            cls.skill = ROOT / "plugins/neqsim/skills/neqsim"
        cls.scripts = cls.skill / "scripts"
        cls.work = Path(temp.name) / "work"
        cls.work.mkdir()

    def run_script(self, name, *args, env=None, check=True):
        environment = {**os.environ, "NEQSIM_OFFLINE": "1", **(env or {})}
        return subprocess.run(
            [sys.executable, "-I", "-S", str(self.scripts / name), *args],
            text=True,
            capture_output=True,
            check=check,
            cwd=self.work,
            env=environment,
        )

    def test_characterization_prompt_routes_to_the_specialist(self):
        result = self.run_script(
            "route.py",
            "do fluid characterization and PVT simulation for the reservoir wet gas",
            "--json",
            "--no-receipt",
        )
        route = json.loads(result.stdout)
        ids = [item["id"] for item in route["workflows"]]
        self.assertEqual(route["route"], "study plan")
        self.assertEqual(ids, ["pvt-agent", "fluid-characterization-agent"])
        skills = {
            skill["id"]
            for item in route["workflows"]
            for skill in item["required_skills"]
        }
        self.assertIn("neqsim-pvt-regression-characterization-factor", skills)
        self.assertIn("neqsim-fluid-quality-check", skills)

    def test_unmatched_intent_gives_candidates_and_a_receipt(self):
        receipt = self.work / "candidates.json"
        result = self.run_script(
            "route.py",
            "design a heat exchanger network for waste heat recovery",
            "--receipt",
            str(receipt),
        )
        self.assertIn("catalog search", result.stdout)
        data = json.loads(receipt.read_text())
        roles = [item["role"] for item in data["workflows"]]
        self.assertEqual(data["route"], "catalog search")
        self.assertIn("selected", roles)
        self.assertIn("candidate", roles)
        self.assertTrue(all(item["read"] is False for item in data["workflows"]))

    def test_request_without_a_match_fails(self):
        result = self.run_script("route.py", "zzzzqq xxyyzz", "--no-receipt", check=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("No pinned workflow matches", result.stderr)

    def test_read_from_local_checkout_marks_the_receipt(self):
        roots = self.work / "roots"
        target = roots / "neqsim-community-agents/agents/pvt-agent/AGENT.md"
        target.parent.mkdir(parents=True)
        text = "test agent text\n"
        target.write_text(text)
        receipt = self.work / "read.json"
        self.run_script("route.py", "natural gas phase envelope", "--receipt", str(receipt))
        result = self.run_script(
            "catalog.py", "--read", "pvt-agent", "--kind", "agent", "--source",
            "community", "--receipt", str(receipt),
            env={"NEQSIM_WORKFLOW_ROOTS": str(roots)},
        )
        self.assertEqual(result.stdout, text)
        self.assertIn("sha256", result.stderr)
        items = {i["id"]: i for i in json.loads(receipt.read_text())["workflows"]}
        self.assertTrue(items["pvt-agent"]["read"])
        self.assertEqual(
            items["pvt-agent"]["sha256"], hashlib.sha256(text.encode()).hexdigest()
        )
        self.assertFalse(items["neqsim-fluid-quality-check"]["read"])

    def test_offline_read_without_a_source_names_the_pinned_link(self):
        result = self.run_script(
            "catalog.py", "--read", "pvt-agent", "--kind", "agent", "--source",
            "community", env={"NEQSIM_CACHE": str(self.work / "empty-cache")},
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("22c0735c569d16b18e1fd0c05c67c78a626eeb49", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_checkout_on_another_revision_is_not_used(self):
        roots = self.work / "wrong-rev"
        repo = roots / "neqsim-community-agents"
        target = repo / "agents/pvt-agent/AGENT.md"
        target.parent.mkdir(parents=True)
        target.write_text("wrong revision\n")
        try:
            for command in (
                ["init", "-q"],
                ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                 "--allow-empty", "-m", "x"],
            ):
                subprocess.run(["git", "-C", str(repo), *command], check=True)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("git is not available")
        result = self.run_script(
            "catalog.py", "--read", "pvt-agent", "--kind", "agent", "--source",
            "community",
            env={"NEQSIM_WORKFLOW_ROOTS": str(roots),
                 "NEQSIM_CACHE": str(self.work / "empty-cache-2")},
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("wrong revision", result.stdout)

    def test_read_needs_exact_identity(self):
        result = self.run_script("catalog.py", "--read", "pvt-agent", check=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--read requires", result.stderr)

    def test_uncharacterized_fluid_points_to_routing(self):
        result = self.run_script("fluid_library.py", "show", "reservoir-wet-gas-uncharacterized")
        self.assertIn("route.py", result.stdout)
        self.assertIn("bubble point", result.stdout)


if __name__ == "__main__":
    unittest.main()
