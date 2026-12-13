"""Find pinned public NeqSim skills and agents and print their GitHub source URLs."""

import argparse
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflow_registry import AGENTS, CORE, SKILLS, Registry

REFERENCES = Path(__file__).resolve().parent.parent / "references"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "query", nargs="?", default="", help="ID substring or space-separated terms"
    )
    parser.add_argument("--kind", choices=["agent", "skill"])
    parser.add_argument(
        "--source", choices=["core", "community"], help="workflow origin"
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="search descriptions too and return pinned JSON lines",
    )
    parser.add_argument(
        "--resolve",
        action="store_true",
        help="resolve an exact ID and its required skills",
    )
    parser.add_argument(
        "--revision", help="require this exact root commit with --resolve"
    )
    args = parser.parse_args()
    if args.resolve:
        if not args.query or not args.kind or not args.source or args.details:
            parser.error(
                "--resolve requires an ID, --kind and --source, without --details"
            )
        repo = (
            CORE
            if args.source == "core"
            else (AGENTS if args.kind == "agent" else SKILLS)
        )
        try:
            result = Registry(REFERENCES).resolve(
                repo, args.kind, args.query, args.revision
            )
        except (OSError, ValueError, KeyError) as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return
    if args.revision is not None:
        parser.error("--revision requires --resolve")
    index = REFERENCES / "workflows.json"
    if not index.is_file():
        parser.error("missing workflow index, reinstall the session plugin")
    metadata = json.loads(index.read_text(encoding="utf-8"))
    terms = args.query.casefold().split()
    revisions = json.loads((REFERENCES / "sources.json").read_text())
    with (REFERENCES / "catalog.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if args.kind and args.kind != row["kind"]:
                continue
            repo = row["repo"]
            origin = "core" if repo == "neqsim" else "community"
            if args.source and args.source != origin:
                continue
            entry = metadata[repo + "/" + row["path"]]
            if entry.get("missing_required_skills") and not args.details:
                continue
            info = entry if args.details else {}
            haystack = row["id"] + " " + str(info.get("description", ""))
            if all(term in haystack.casefold() for term in terms):
                url = f"https://github.com/equinor/{repo}/blob/{revisions[repo]}/{row['path']}"
                if args.details:
                    print(json.dumps({**row, **info, "url": url}))
                else:
                    print(row["kind"], row["id"], url, sep="\t")


if __name__ == "__main__":
    main()
