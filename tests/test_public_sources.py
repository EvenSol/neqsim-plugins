"""Keep enterprise repository pins out of the public build before any fetch."""

import json
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

spec = spec_from_file_location("plugin_build", Path(__file__).resolve().parents[1] / "tools/build.py")
build = module_from_spec(spec)
spec.loader.exec_module(build)


class PublicSourcesTest(unittest.TestCase):
    def test_extra_private_source_rejected_before_fetch(self):
        revisions = json.loads((build.REFERENCES / "sources.json").read_text())
        revisions["fictional-private-skills"] = "0" * 40
        with TemporaryDirectory() as tmp, patch.object(build, "REFERENCES", Path(tmp)):
            (Path(tmp) / "sources.json").write_text(json.dumps(revisions))
            with patch.object(build.subprocess, "run") as fetch:
                with self.assertRaisesRegex(SystemExit, "three public"):
                    build.source_repos(Path(tmp), fetch=True)
                fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
