"""Find pinned public NeqSim skills and agents and print their GitHub source URLs."""

import argparse
import csv
import json
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent.parent / "references"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="", help="ID substring or space-separated terms")
    parser.add_argument("--kind", choices=["agent", "skill"])
    parser.add_argument("--source", choices=["core", "community"], help="workflow origin")
    args = parser.parse_args()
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
            if all(term in row["id"].casefold() for term in terms):
                url = f"https://github.com/equinor/{repo}/blob/{revisions[repo]}/{row['path']}"
                print(row["kind"], row["id"], url, sep="\t")


if __name__ == "__main__":
    main()
