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
