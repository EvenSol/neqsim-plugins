"""Default discovery and machine-readable empty results."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/neqsim/skills/neqsim/scripts/catalog.py"


class Discovery(unittest.TestCase):
    def search(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], text=True,
                              capture_output=True, check=True)

    def test_fields(self):
        index = json.loads((SCRIPT.parents[1] / "references/workflows.json").read_text())
        item = next(x for x in index.values() if x.get("calculation_basis") and x.get("description"))
        self.assertTrue(self.search(item["calculation_basis"]).stdout)
        self.assertTrue(self.search(" ".join(item["description"].split()[:4])).stdout)

    def test_typo(self):
        result = self.search("neqsim-e300-fluid-ioo", "--details")
        self.assertEqual("", result.stdout)
        self.assertIn("neqsim-e300-fluid-io", result.stderr)
        self.assertIn("upstream code", result.stderr)
