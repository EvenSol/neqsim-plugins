"""Real packaged-MCP restart qualification for the portable E300 project bridge."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/neqsim/skills/neqsim/scripts"
REFERENCES = ROOT / "plugins/neqsim/skills/neqsim/references"


def run(*arguments, env):
    """Run one isolated client process and require one JSON result."""
    output = subprocess.check_output(
        [sys.executable, "-P", SCRIPTS / "e300_project.py", *arguments],
        cwd=ROOT,
        env=env,
        text=True,
        timeout=180,
    )
    return json.loads(output)


def main():
    """Save, restart, open, append, restart and reopen one real E300 train."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        project_store = root / "projects"
        project_store.mkdir()
        case = root / "train.case.json"
        receipt1 = root / "revision-1.json"
        receipt2 = root / "revision-2.json"
        subprocess.check_call(
            [
                sys.executable,
                "-P",
                SCRIPTS / "e300_case.py",
                "save",
                REFERENCES / "e300-train.json",
                REFERENCES / "e300-train.e300",
                case,
            ],
            cwd=ROOT,
            timeout=30,
        )
        env = {
            **os.environ,
            "NEQSIM_MCP_PROJECT_DIRECTORY": str(project_store),
            "NEQSIM_MCP_API_KEY": "public-ci-project-identity",
        }
        first = run(
            "save", case, receipt1, "--name", "e300-train", "--version", "case-1", env=env
        )
        assert first["projectRevision"] == 1
        opened = run("open", receipt1, env=env)
        assert opened["status"] == "success"
        second = run(
            "save",
            case,
            receipt2,
            "--name",
            "e300-train",
            "--version",
            "case-2",
            "--append",
            receipt1,
            env=env,
        )
        assert second["projectId"] == first["projectId"]
        assert second["projectRevision"] == 2
        reopened = run("open", receipt2, env=env)
        assert reopened["status"] == "success"
    print("portable E300 project restart qualification: 4/4 operations passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
