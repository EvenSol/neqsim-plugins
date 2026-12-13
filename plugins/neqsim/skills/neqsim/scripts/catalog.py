"""Find pinned public NeqSim skills and agents and print their GitHub source URLs."""

import argparse
import csv
import difflib
import sys
import json
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent.parent / "references"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "query", nargs="?", default="", help="Search ID, description and calculation basis"
    )
    parser.add_argument("--kind", choices=["agent", "skill"])
    parser.add_argument(
        "--source", choices=["core", "community"], help="workflow origin"
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="return pinned JSON lines including unavailable dependencies",
    )
    args = parser.parse_args()
    index = REFERENCES / "workflows.json"
    if not index.is_file():
        parser.error("missing workflow index, reinstall the session plugin")
    metadata = json.loads(index.read_text(encoding="utf-8"))
    terms = args.query.casefold().split()
    revisions = json.loads((REFERENCES / "sources.json").read_text())
    names = set()
    found = False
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
            names.add(row["id"])
            haystack = " ".join([row["id"], str(entry.get("description", "")),
                                 str(entry.get("calculation_basis", ""))])
            if all(term in haystack.casefold() for term in terms):
                found = True
                url = f"https://github.com/equinor/{repo}/blob/{revisions[repo]}/{row['path']}"
                if args.details:
                    print(json.dumps({**row, **entry, "url": url}))
                else:
                    print(row["kind"], row["id"], url, sep="\t")

    if terms and not found:
        query = "-".join(terms)
        matches = difflib.get_close_matches(query, sorted(names), n=4, cutoff=0.52)
        print("No pinned workflow matches. Search the upstream code or ask for the method reference.", file=sys.stderr)
        if matches:
            print("Did you mean " + ", ".join(matches) + "?", file=sys.stderr)


if __name__ == "__main__":
    main()
