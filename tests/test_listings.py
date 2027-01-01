"""Check the listing metadata each client shows, without building or network access."""

import json
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/neqsim"
# Read only by Anthropic's directory and rejected as unknown in a marketplace entry.
DIRECTORY_ONLY = {
    "icon",
    "documentationUrl",
    "supportUrl",
    "privacyPolicyUrl",
    "termsOfServiceUrl",
}


class ClaudeListingTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(
            (PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8")
        )
        self.market = json.loads(
            (ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8")
        )

    def test_manifest_presentation(self):
        manifest = self.manifest
        self.assertEqual(manifest["displayName"], "NeqSim")
        self.assertTrue(manifest["author"]["name"])
        self.assertTrue(manifest["keywords"])
        for field in ("homepage", "documentationUrl", "supportUrl"):
            self.assertTrue(manifest[field].startswith("https://"), field)
        canonical = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        for field in ("name", "version", "description", "license"):
            self.assertEqual(manifest[field], canonical[field], field)

    def test_icon_is_a_square_png_inside_the_plugin(self):
        icon = self.manifest["icon"]
        self.assertTrue(icon.startswith("./assets/"))
        image = (PLUGIN / icon[2:]).read_bytes()
        self.assertTrue(image.startswith(b"\x89PNG\r\n\x1a\n"))
        width, height = struct.unpack_from(">II", image, 16)
        self.assertEqual(width, height)
        self.assertGreaterEqual(width, 256)

    def test_marketplace_entry(self):
        self.assertTrue(self.market["description"])
        (entry,) = self.market["plugins"]
        self.assertEqual(entry["name"], self.manifest["name"])
        self.assertEqual(entry["displayName"], self.manifest["displayName"])
        self.assertTrue(entry["category"] and entry["tags"])
        self.assertFalse(DIRECTORY_ONLY & set(entry))
        # plugin.json wins on version, so the entry must not carry a second copy.
        self.assertNotIn("version", entry)


class PortableListingTest(unittest.TestCase):
    """Copilot CLI, VS Code, Codex and ChatGPT read the root Agent Plugins manifest."""

    def setUp(self):
        self.manifest = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.claude = json.loads(
            (PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8")
        )

    def test_shared_fields_match_the_claude_manifest(self):
        self.assertIn("agent-plugins.org/schemas/1.", self.manifest["$schema"])
        for field in ("author", "homepage", "repository", "keywords"):
            self.assertEqual(self.manifest[field], self.claude[field], field)
        # Agent Plugins 1.0 reports unknown top-level fields, so keep to its set.
        allowed = {
            "$schema",
            "name",
            "version",
            "description",
            "author",
            "homepage",
            "repository",
            "license",
            "keywords",
            "extensions",
        }
        self.assertFalse(set(self.manifest) - allowed)

    def test_openai_interface(self):
        listing = self.manifest["extensions"]["com.openai"]["interface"]
        self.assertEqual(listing["displayName"], self.claude["displayName"])
        self.assertRegex(listing["brandColor"], r"^#[0-9A-Fa-f]{6}$")
        self.assertEqual(listing["websiteURL"], self.manifest["homepage"])
        for field in ("logo", "composerIcon"):
            self.assertTrue((PLUGIN / listing[field][2:]).is_file(), field)
        self.assertTrue(1 <= len(listing["defaultPrompt"]) <= 3)

    def test_copilot_marketplace_entry(self):
        market = json.loads(
            (ROOT / ".github/plugin/marketplace.json").read_text(encoding="utf-8")
        )
        self.assertTrue(market["metadata"]["description"])
        (entry,) = market["plugins"]
        self.assertEqual(entry["name"], self.manifest["name"])
        self.assertEqual(entry["version"], self.manifest["version"])
        for field in ("author", "homepage", "repository", "license", "keywords"):
            self.assertEqual(entry[field], self.manifest[field], field)
        self.assertTrue(entry["category"] and entry["tags"])

    def test_codex_marketplace_entry(self):
        market = json.loads(
            (ROOT / ".agents/plugins/marketplace.json").read_text(encoding="utf-8")
        )
        self.assertEqual(market["interface"]["displayName"], "NeqSim")
        (entry,) = market["plugins"]
        self.assertEqual(entry["name"], self.manifest["name"])
        self.assertTrue((ROOT / entry["source"]["path"] / "plugin.json").is_file())
        self.assertEqual(entry["policy"]["installation"], "AVAILABLE")
        self.assertTrue(entry["category"])

    def test_readme_shows_the_logo_and_every_client(self):
        readme = (PLUGIN / "README.md").read_text(encoding="utf-8")
        self.assertIn("./assets/neqsim-logo.png", readme)
        for client in ("Claude", "Copilot CLI", "VS Code", "Codex", "ChatGPT"):
            self.assertIn(client, readme)


class UserFacingPages(unittest.TestCase):
    """The plugin page, the manual and the help entry points ship together."""

    def test_every_skill_is_named_after_its_folder(self):
        import re

        folders = sorted(p.name for p in (PLUGIN / "skills").iterdir() if p.is_dir())
        self.assertEqual(folders, ["help", "neqsim", "report-issue"])
        for folder in folders:
            text = (PLUGIN / "skills" / folder / "SKILL.md").read_text(encoding="utf-8")
            header = text.split("---\n")[1]
            self.assertEqual(re.search(r"^name: (.+)$", header, re.M).group(1), folder)
            self.assertRegex(header, r"(?m)^description: .{40,}$")

    def test_manual_version_matches_manifest(self):
        import re

        manifest = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        manual = (PLUGIN / "USER_MANUAL.md").read_text(encoding="utf-8")
        version = re.search(r"(?m)^Plugin (\S+) · NeqSim ", manual)
        self.assertIsNotNone(version, "manual must name the plugin release")
        self.assertEqual(version.group(1), manifest["version"])

    def test_gallery_replay_keeps_versioned_evidence(self):
        import re

        gallery = ROOT / "docs/calculation-gallery"
        source = (PLUGIN / "skills/neqsim/scripts/_runtime_release.py").read_text(encoding="utf-8")
        manual = (PLUGIN / "USER_MANUAL.md").read_text(encoding="utf-8")
        current_release = re.search(r'(?m)^RELEASE = "([^"]+)"', source).group(1)
        current_digest = re.search(r'(?m)^SHA256 = "([^"]+)"', source).group(1)
        self.assertIn(f"NeqSim {current_release} MCP runner", manual)
        replays = {
            "4.0.0-alpha.1": "943d0ac23ecdf5878e5d1839855e50eb8c82df99737526f7dc3fd34797b56b81",
            current_release: current_digest,
        }
        for release, digest in replays.items():
            with self.subTest(release=release):
                file = f"replay-{release}.json"
                data = json.loads((gallery / file).read_text(encoding="utf-8"))
                self.assertEqual(data["provenance"]["runner_release"], release)
                self.assertEqual(data["provenance"]["runner_sha256"], digest)
                self.assertEqual(
                    set(data["wall_seconds"]),
                    {"flash", "envelope", "compression", "models", "pipeline", "relief", "dynamic"},
                )
                self.assertEqual(len(data["checks"]), 9)
                self.assertTrue(all(entry["passed"] for entry in data["checks"]))
                self.assertIn(file, manual)
                self.assertIn("not a chat conversation", data["provenance"]["client"])
        self.assertTrue((gallery / "results.json").is_file(), "historical results must remain")

    def test_manual_links_and_figures_resolve(self):
        import re

        for page in ("README.md", "USER_MANUAL.md"):
            text = (PLUGIN / page).read_text(encoding="utf-8")
            targets = re.findall(r"\]\(([^)#][^)]*)\)", text) + re.findall(r'src="([^"]+)"', text)
            self.assertTrue(targets, page)
            for target in targets:
                if target.startswith("https://"):
                    continue
                with self.subTest(page=page, target=target):
                    self.assertTrue((PLUGIN / target.split("#")[0]).is_file(), target)
        manual = (PLUGIN / "USER_MANUAL.md").read_text(encoding="utf-8")
        headings = {
            re.sub(r"[^a-z0-9 -]", "", title.lower()).replace(" ", "-")
            for title in re.findall(r"(?m)^#{2,3} (.+)$", manual)
        }
        for anchor in set(re.findall(r"\]\(#([^)]+)\)", manual)):
            with self.subTest(anchor=anchor):
                self.assertIn(anchor, headings)
        for word in ("/neqsim:help", "/neqsim:report-issue", "MCP server first"):
            self.assertIn(word, manual)

    def test_help_skill_points_to_the_manual_and_the_doctor(self):
        text = (PLUGIN / "skills/help/SKILL.md").read_text(encoding="utf-8")
        for needle in ("USER_MANUAL.md", "${CLAUDE_PLUGIN_ROOT}", "mcp_stdio.py --doctor"):
            self.assertIn(needle, text)
        self.assertTrue((PLUGIN / "skills/neqsim/scripts/report_issue.py").is_file())


if __name__ == "__main__":
    unittest.main()
