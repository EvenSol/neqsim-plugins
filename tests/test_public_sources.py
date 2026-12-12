"""Keep enterprise repository pins out of the public build before any fetch."""

import json
import subprocess
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

spec = spec_from_file_location(
    "plugin_build", Path(__file__).resolve().parents[1] / "tools/build.py"
)
build = module_from_spec(spec)
spec.loader.exec_module(build)


class PublicSourcesTest(unittest.TestCase):
    def test_only_committed_files_from_the_pin_are_visible(self):
        with TemporaryDirectory() as tmp:
            repo = Path(tmp) / "public"
            subprocess.run(["git", "init", "-q", repo], check=True)
            (repo / "data").write_text("pinned")
            subprocess.run(["git", "-C", repo, "add", "data"], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    repo,
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.org",
                    "commit",
                    "-qm",
                    "pin",
                ],
                check=True,
            )
            pin = subprocess.check_output(
                ["git", "-C", repo, "rev-parse", "HEAD"], text=True
            ).strip()
            (repo / "data").write_text("overlay")
            (repo / "private").write_text("private")
            (repo.parent / "neqsim-enterprise-skills").mkdir()
            view = build.isolate_sources(
                {"public": repo}, Path(tmp) / "stage", {"public": pin}
            )["public"]
            self.assertEqual((view / "data").read_text(), "pinned")
            self.assertFalse((view / "private").exists())
            self.assertFalse((view.parent / "neqsim-enterprise-skills").exists())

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
