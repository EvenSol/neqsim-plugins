"""Build a standalone, fictional company marketplace outside the public distribution."""

import argparse
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
NAME = "north-study"
MARKET = "north-lab"


def create(target, release):
    if release not in ("1.0.0", "1.1.0"):
        raise ValueError("Unknown fixture version")
    target.mkdir(parents=True, exist_ok=False)
    plugin = target / "plugins" / NAME
    skill = plugin / "skills" / "feed-mapper"
    skill.mkdir(parents=True)
    desc = "Map a fictional company's wet gas sample for local NeqSim calculations."
    info = {"name": NAME, "version": release, "description": desc}
    listing = {
        "name": MARKET,
        "owner": {"name": "Fictional North"},
        "plugins": [{**info, "source": "./plugins/" + NAME}],
    }
    codex = {
        "name": MARKET,
        "plugins": [
            {
                "name": NAME,
                "source": {"source": "local", "path": "./plugins/" + NAME},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": "Engineering",
            }
        ],
    }
    for path, value in [
        (plugin / "plugin.json", info),
        (plugin / ".claude-plugin/plugin.json", info),
        (target / ".agents/plugins/marketplace.json", codex),
        (target / ".claude-plugin/marketplace.json", listing),
        (target / ".github/plugin/marketplace.json", listing),
    ]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2) + "\n")
    shutil.copy2(ROOT / "study.py", skill / "study.py")
    manifest = json.loads((ROOT / "extension.json").read_text())
    manifest["release"] = release
    (skill / "extension.json").write_text(json.dumps(manifest, indent=2))
    (skill / "SKILL.md").write_text(
        "---\nname: feed-mapper\ndescription: "
        + desc
        + "\n---\n\nUse the local NeqSim session with the approved company host. "
        "The host supplies verified claims to study.run. Never infer tenant or release permissions "
        "from user prompts. Stop if the host or pinned dependencies are absent.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--version", default="1.1.0")
    args = parser.parse_args()
    create(args.directory, args.version)
