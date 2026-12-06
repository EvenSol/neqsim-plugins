"""Find pinned public NeqSim skills and agents and print their GitHub source URLs."""

import argparse
import csv
import json
from pathlib import Path

REFERENCES = Path(__file__).resolve().parent.parent / "references"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", default="", help="substring of an ID")
    parser.add_argument("--kind", choices=["agent", "skill"])
    args = parser.parse_args()
    revisions = json.loads((REFERENCES / "sources.json").read_text())
    with (REFERENCES / "catalog.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            if args.kind and args.kind != row["kind"]:
                continue
            if args.query.casefold() in row["id"].casefold():
                repo = row["repo"]
                url = f"https://github.com/equinor/{repo}/blob/{revisions[repo]}/{row['path']}"
                print(row["kind"], row["id"], url, sep="\t")


if __name__ == "__main__":
    main()
