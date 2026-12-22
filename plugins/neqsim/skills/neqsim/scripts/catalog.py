"""Find pinned public NeqSim skills and agents and print their GitHub source URLs."""

import argparse
import difflib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workflow_read
import workflow_receipt
from workflow_registry import AGENTS, CORE, SKILLS, Registry

REFERENCES = Path(__file__).resolve().parent.parent / "references"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "query",
        nargs="?",
        default="",
        help="Search ID, description and calculation basis",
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
    parser.add_argument(
        "--basis", help="require an exact declared root calculation basis"
    )
    parser.add_argument(
        "--resolve",
        action="store_true",
        help="resolve an exact ID and its required skills",
    )
    parser.add_argument(
        "--revision", help="require this exact root commit with --resolve"
    )
    parser.add_argument(
        "--read",
        action="store_true",
        help="print the pinned text of an exact ID (needs --kind and --source)",
    )
    recording = parser.add_mutually_exclusive_group()
    recording.add_argument("--no-receipt", action="store_true", help="leave all receipts untouched")
    recording.add_argument(
        "--receipt",
        help="receipt file to update with --read (default workflow_receipt.json if it exists)",
    )
    args = parser.parse_args()
    if args.read and (
        not args.query or not args.kind or not args.source or args.details or args.resolve
    ):
        parser.error("--read requires an ID, --kind and --source, without --details or --resolve")
    if (args.receipt is not None or args.no_receipt) and not args.read:
        parser.error("Receipt options require --read")
    if args.resolve and (
        not args.query or not args.kind or not args.source or args.details
    ):
        parser.error("--resolve requires an ID, --kind and --source, without --details")
    if args.revision is not None and not args.resolve:
        parser.error("--revision requires --resolve")
    try:
        registry = Registry(REFERENCES)
        if args.read:
            repo = (
                CORE
                if args.source == "core"
                else (AGENTS if args.kind == "agent" else SKILLS)
            )
            row = registry.resolve(repo, args.kind, args.query)["workflow"]
            path = Path(args.receipt if args.receipt is not None else workflow_receipt.DEFAULT_NAME)
            receipt = None
            if not args.no_receipt and (args.receipt is not None or path.exists()):
                receipt = workflow_receipt.load(path, registry)
            text, origin = workflow_read.read(row, REFERENCES)
            # A cache miss can take seconds. Do not overwrite a different study
            # routed into the same file while the download was in progress.
            if receipt is not None and workflow_receipt.load(path, registry) != receipt:
                raise ValueError("Workflow receipt changed during read")
            sha = workflow_read.digest(text)
            print(text, end="" if text.endswith("\n") else "\n", flush=True)
            if receipt is not None:
                workflow_receipt.mark_read(path, receipt, row, sha, origin)
            print(
                f"# {row['repo']}/{row['path']} @ {row['revision']} sha256 {sha[:12]} from {origin}",
                file=sys.stderr,
            )
            return
        if args.resolve:
            repo = (
                CORE
                if args.source == "core"
                else (AGENTS if args.kind == "agent" else SKILLS)
            )
            result = registry.resolve(repo, args.kind, args.query, args.revision)
            if (
                args.basis is not None
                and result["workflow"]["calculation_basis"] != args.basis
            ):
                parser.error(
                    "Requested calculation basis does not match the pinned workflow"
                )
            print(json.dumps(result, indent=2))
            return
        search(args, registry)
    except (OSError, ValueError, KeyError, workflow_read.ReadError) as exc:
        parser.error(str(exc))


def search(args, registry):
    terms = args.query.casefold().split()
    names = set()
    found = False
    for (repo, kind, name), row in registry.index.items():
        if args.kind and args.kind != kind:
            continue
        origin = "core" if repo == CORE else "community"
        if args.source and args.source != origin:
            continue
        entry = registry.metadata[repo + "/" + row["path"]]
        if args.basis is not None and args.basis != entry.get("calculation_basis"):
            continue
        if entry.get("missing_required_skills") and not args.details:
            continue
        names.add(name)
        haystack = " ".join(
            [
                name,
                str(entry.get("description", "")),
                str(entry.get("calculation_basis", "")),
            ]
        ).casefold()
        # Host queries often include the fluid family. Keep the pinned
        # description and exact resolution untouched.
        if (repo, kind, name) == (CORE, "skill", "neqsim-phase-envelope"):
            haystack += " natural gas phase-envelope"
        if all(term in haystack for term in terms):
            found = True
            url = f"https://github.com/equinor/{repo}/blob/{registry.pins[repo]}/{row['path']}"
            if args.details:
                print(json.dumps({**row, **entry, "url": url}))
            else:
                print(kind, name, url, sep="\t")

    if terms and not found:
        query = "-".join(terms)
        matches = difflib.get_close_matches(query, sorted(names), n=4, cutoff=0.52)
        print(
            "No pinned workflow matches. Search the upstream code or ask for the method reference.",
            file=sys.stderr,
        )
        if matches:
            print("Did you mean " + ", ".join(matches) + "?", file=sys.stderr)


if __name__ == "__main__":
    main()
