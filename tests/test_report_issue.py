"""Check the issue draft helper: it sends nothing and leaks no local details."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlparse

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/neqsim/skills/neqsim/scripts"
HELPER = SCRIPTS / "report_issue.py"


def run(*args, env=None):
    return subprocess.run(
        [sys.executable, "-I", "-S", str(HELPER), *args],
        capture_output=True,
        text=True,
        env=env,
    )


class IssueDraft(unittest.TestCase):
    def test_bug_draft_has_sections_versions_and_a_prefilled_link(self):
        with TemporaryDirectory() as home:
            env = {**os.environ, "HOME": home, "NEQSIM_MCP_CACHE": home}
            env.pop("NEQSIM_MCP_JAR", None)
            done = run(
                "--kind", "bug", "--target", "neqsim",
                "--title", "  runProcess   fails without a compressor map ",
                "--description", "It fails with a generic error.",
                "--expected", "An error that names the missing map.",
                "--steps", "Run the invented methane case with useCompressorChart true.",
                "--client", "Claude Code",
                env=env,
            )
            self.assertEqual(done.returncode, 0, done.stderr)
            report = json.loads(done.stdout)
            self.assertIs(report["sent"], False)
            self.assertEqual(report["repository"], "equinor/neqsim")
            self.assertEqual(report["title"], "runProcess fails without a compressor map")
            body = report["body"]
            for heading in ("What happened", "What I expected", "Steps to reproduce", "Environment", "Before you submit"):
                self.assertIn("### " + heading, body)
            for row in ("| Client | Claude Code |", "| NeqSim runner | ", "| Java | ", "| Python | ", "| Operating system | "):
                self.assertIn(row, body)
            self.assertIn("no confidential compositions", body)
            # Versions only: no home folder, cache path or user name.
            self.assertNotIn(home, body)
            self.assertNotIn(str(Path.home()), body)
            link = urlparse(report["url"])
            self.assertEqual((link.scheme, link.netloc), ("https", "github.com"))
            self.assertEqual(link.path, "/equinor/neqsim/issues/new")
            query = parse_qs(link.query)
            self.assertEqual(query["title"], [report["title"]])
            self.assertEqual(query["body"], [body])
            self.assertIs(report["url_holds_full_report"], True)

    def test_suggestion_goes_to_the_plugin_by_default_and_can_be_saved(self):
        with TemporaryDirectory() as folder:
            saved = Path(folder) / "idea.md"
            text = Path(folder) / "text.md"
            text.write_text("Offer a compact flash reply.\n", encoding="utf-8-sig")
            args = ("--kind", "suggestion", "--title", "Compact flash reply",
                    "--description-file", str(text), "--output", str(saved))
            done = run(*args)
            self.assertEqual(done.returncode, 0, done.stderr)
            report = json.loads(done.stdout)
            self.assertEqual(report["repository"], "equinor/neqsim-plugins")
            self.assertIn("### Suggestion\n\nOffer a compact flash reply.", report["body"])
            self.assertNotIn("Steps to reproduce", report["body"])
            self.assertEqual(saved.read_text(encoding="utf-8"), "# Compact flash reply\n\n" + report["body"])
            again = run(*args)
            self.assertEqual(again.returncode, 2)
            self.assertIn("already exists", again.stderr)
            self.assertFalse(again.stdout)

    def test_long_reports_keep_the_text_out_of_the_link(self):
        done = run("--kind", "bug", "--title", "Long", "--description", "x" * 9000)
        self.assertEqual(done.returncode, 0, done.stderr)
        report = json.loads(done.stdout)
        self.assertIs(report["url_holds_full_report"], False)
        self.assertLess(len(report["url"]), 1000)
        self.assertIn("x" * 9000, report["body"])

    def test_missing_text_is_refused(self):
        for args in (
            ("--kind", "bug", "--title", "No text"),
            ("--kind", "bug", "--title", " ", "--description", "text"),
            ("--kind", "bug", "--title", "Both", "--description", "a", "--description-file", "b"),
            ("--kind", "question", "--title", "Wrong kind", "--description", "a"),
        ):
            with self.subTest(args=args):
                done = run(*args)
                self.assertEqual(done.returncode, 2)
                self.assertFalse(done.stdout)
                self.assertNotIn("Traceback", done.stderr)


if __name__ == "__main__":
    unittest.main()
