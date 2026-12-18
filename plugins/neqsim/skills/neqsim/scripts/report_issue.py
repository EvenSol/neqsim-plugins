"""Draft a bug report or suggestion for the user to file. Nothing is sent."""

import argparse
import json
import platform
import shutil
import sys
from pathlib import Path
from urllib.parse import urlencode

# Hosts that set PYTHONSAFEPATH=1 (or run python -P) omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_session import RELEASE

REPOSITORIES = {
    "plugin": "equinor/neqsim-plugins",
    "neqsim": "equinor/neqsim",
    "agents": "equinor/neqsim-community-agents",
    "skills": "equinor/neqsim-community-skills",
}
# GitHub rejects very long links. Past this size the link carries a short note
# and the full text stays in the draft for the user to paste.
URL_LIMIT = 6000
CONFIRM = (
    "- [ ] This report holds no confidential compositions, well, field or asset "
    "names, or project figures. The steps use a public or invented case."
)


def environment():
    """Versions only. No paths, user names or host names leave this function."""
    from importlib.metadata import PackageNotFoundError, version

    from mcp_stdio import client_version, java_major, runtime_path, verified

    java = shutil.which("java")
    path, trusted = runtime_path()
    try:
        plugin = client_version()
    except ValueError:
        plugin = "unknown"
    try:
        wheel = version("neqsim")
    except PackageNotFoundError:
        wheel = "not installed"
    major = java_major(java) if java else None
    return [
        ("NeqSim plugin", plugin),
        ("NeqSim runner", RELEASE),
        ("NeqSim Python wheel", wheel),
        ("Java", str(major) if major else ("found, version unknown" if java else "not found")),
        ("Runner available", "yes" if path.is_file() and (trusted or verified(path)) else "no"),
        ("Python", platform.python_version()),
        ("Operating system", f"{platform.system()} {platform.machine()}".strip()),
    ]


def text_from(value, file):
    if value and file:
        raise ValueError("Give the text or a file, not both")
    if file:
        return Path(file).read_text(encoding="utf-8-sig").strip()
    return (value or "").strip()


def draft(kind, title, description, expected, steps, client):
    if not title.strip():
        raise ValueError("A title is required")
    if not description:
        raise ValueError("Describe what happened or what you suggest")
    parts = []
    if kind == "bug":
        parts += ["### What happened", description]
        parts += ["### What I expected", expected or "_Not stated._"]
        parts += [
            "### Steps to reproduce",
            steps or "_Not stated. Add the smallest public or invented case that shows it._",
        ]
    else:
        parts += ["### Suggestion", description]
        parts += ["### Why it would help", expected or "_Not stated._"]
        if steps:
            parts += ["### Example", steps]
    rows = environment()
    if client:
        rows.insert(0, ("Client", client))
    table = ["| Item | Value |", "| --- | --- |"]
    table += [f"| {name} | {value} |" for name, value in rows]
    parts += ["### Environment", "\n".join(table)]
    parts += ["### Before you submit", CONFIRM]
    return "\n\n".join(parts) + "\n"


def link(repository, title, body):
    url = f"https://github.com/{repository}/issues/new?" + urlencode(
        {"title": title, "body": body}
    )
    if len(url) <= URL_LIMIT:
        return url, True
    short = "Paste the full report here from the draft that the assistant gave you.\n"
    return (
        f"https://github.com/{repository}/issues/new?"
        + urlencode({"title": title, "body": short}),
        False,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--kind", choices=("bug", "suggestion"), required=True)
    parser.add_argument(
        "--target",
        choices=sorted(REPOSITORIES),
        default="plugin",
        help="plugin: install, start-up and guidance. neqsim: calculations, models and "
        "MCP tools. agents or skills: a community workflow",
    )
    parser.add_argument("--title", required=True)
    parser.add_argument("--description", help="what happened, or the suggestion")
    parser.add_argument("--description-file", type=Path)
    parser.add_argument("--expected", help="what you expected, or why it would help")
    parser.add_argument("--steps", help="steps with a public or invented case")
    parser.add_argument("--steps-file", type=Path)
    parser.add_argument("--client", help="for example Claude Code 2.1 or VS Code Copilot")
    parser.add_argument("--output", type=Path, help="write the draft to this new file")
    args = parser.parse_args()
    try:
        description = text_from(args.description, args.description_file)
        steps = text_from(args.steps, args.steps_file)
        title = " ".join(args.title.split())
        body = draft(args.kind, title, description, (args.expected or "").strip(), steps, args.client)
        repository = REPOSITORIES[args.target]
        url, complete = link(repository, title, body)
        if args.output:
            with args.output.open("x", encoding="utf-8") as file:
                file.write(f"# {title}\n\n{body}")
    except FileExistsError:
        parser.error(f"Output already exists: {args.output}")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(
        json.dumps(
            {
                "sent": False,
                "repository": repository,
                "kind": args.kind,
                "title": title,
                "url": url,
                "url_holds_full_report": complete,
                "draft_file": str(args.output) if args.output else None,
                "body": body,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
