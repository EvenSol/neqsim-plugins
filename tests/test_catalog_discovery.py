"""Default discovery and machine-readable empty results."""

import json
from pathlib import Path
import subprocess
import sys
import unittest
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


class Discovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        with ZipFile(ROOT / "dist/neqsim.zip") as archive:
            archive.extractall(temp.name)
        cls.script = Path(temp.name) / "skills/neqsim/scripts/catalog.py"

    def search(self, *args):
        return subprocess.run(
            [sys.executable, "-I", "-S", str(self.script), *args],
            text=True,
            capture_output=True,
            check=True,
        )

    def test_natural_gas_envelope_plan(self):
        prompt = "Report the natural gas phase envelope"
        result = self.search("natural gas phase envelope", "--details")
        hit = next(
            json.loads(line)
            for line in result.stdout.splitlines()
            if json.loads(line)["id"] == "neqsim-phase-envelope"
        )
        self.assertEqual(hit["repo"], "neqsim")
        self.assertFalse(
            self.search("natural gas phase envelope", "--source", "community").stdout
        )

        def plan(query):
            return json.loads(
                subprocess.check_output(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        self.script.with_name("orchestrate.py"),
                        "--plan",
                        query,
                    ],
                    text=True,
                )
            )

        for query in (prompt, "Find the cricondentherm", "PT phase-envelope diagram"):
            with self.subTest(query=query):
                roles = plan(query)
                self.assertEqual([r["id"] for r in roles], ["pvt-agent"])
                skills = {x["id"]: x for x in roles[0]["skills"]}
                self.assertIn("neqsim-fluid-quality-check", skills)
                self.assertIn(skills["neqsim-phase-envelope"]["revision"], hit["url"])
        self.assertIn(
            "process-engineer-agent",
            [r["id"] for r in plan(prompt + " and size the separator")],
        )
        self.assertNotIn(
            "neqsim-phase-envelope",
            [s["id"] for s in plan("phase fractions")[0]["skills"]],
        )

    def test_fields(self):
        index = json.loads(
            (self.script.parents[1] / "references/workflows.json").read_text()
        )
        item = next(
            x
            for x in index.values()
            if x.get("calculation_basis") and x.get("description")
        )
        self.assertTrue(self.search(item["calculation_basis"]).stdout)
        self.assertTrue(self.search(" ".join(item["description"].split()[:4])).stdout)

    def test_typo(self):
        result = self.search("neqsim-e300-fluid-ioo", "--details")
        self.assertEqual("", result.stdout)
        self.assertIn("neqsim-e300-fluid-io", result.stderr)
        self.assertIn("upstream code", result.stderr)

    def test_basis_separates_methods_in_description_matches(self):
        def matches(basis):
            result = self.search(
                "material balance",
                "--kind",
                "skill",
                "--source",
                "community",
                "--basis",
                basis,
                "--details",
            )
            rows = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertTrue(all(row["calculation_basis"] == basis for row in rows))
            return {row["id"] for row in rows}

        self.assertIn("neqsim-opm-open-reservoir-decks", matches("screening"))
        self.assertIn("neqsim-reservoir-history-match-forecast", matches("neqsim-java"))
        self.assertFalse(matches("java"))
        result = self.search("neqsim-forward-separator-trainn", "--basis", "screening")
        self.assertEqual("", result.stdout)
        self.assertNotIn("neqsim-forward-separator-train", result.stderr)


if __name__ == "__main__":
    unittest.main()
