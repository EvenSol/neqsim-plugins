"""Route a request to the pinned NeqSim agents and skills to read before calculating.

Run this first for any study or calculation that is more than a single flash or
property lookup. It prints the matching agent(s), the skills they require and the
command that prints each pinned file. It reads the catalog in this package only
and needs no network. A match is a candidate: skip one that does not fit and say why.
"""

import argparse
import json
from pathlib import Path
import re
import shlex
import sys

# Hosts that set PYTHONSAFEPATH=1 (or run python -P) omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import orchestrate
import workflow_receipt
from workflow_registry import CORE, Registry

REFS = Path(__file__).resolve().parents[1] / "references"
STOP = set(
    "a an and are as at be by can do for from how i in into is it me my of on or "
    "please should that the this to use using want what we with would you your "
    "calculation calculate simulation simulate run make check help need".split()
)


def origin(repo):
    return "core" if repo == CORE else "community"


def search(registry, request, top):
    """Rank pinned workflows whose id or description mentions the request's terms."""
    terms = []
    for word in re.findall(r"[a-z0-9]+", request.casefold()):
        if word in STOP or len(word) < 3:
            continue
        stem = word[:5] if len(word) > 5 else word
        if stem not in terms:
            terms.append(stem)
    scored = []
    for (repo, kind, name), row in registry.index.items():
        meta = registry.metadata.get(repo + "/" + row["path"], {})
        if meta.get("missing_required_skills"):
            continue
        ident = name.casefold().replace("-", " ")
        text = str(meta.get("description", "")).casefold()
        score = sum(3 for t in terms if t in ident) + sum(1 for t in terms if t in text)
        if score:
            scored.append((score + (1 if kind == "agent" else 0), repo, kind, name))
    scored.sort(key=lambda item: (-item[0], item[2] != "agent", item[3]))
    return [(repo, kind, name) for _, repo, kind, name in scored[:top]]


def route(request, top=5):
    registry = Registry(REFS)
    selected = []
    try:
        plan = orchestrate.plan(request, REFS)
        mode = "study plan"
        for step in plan:
            repo = step["source"].partition("/")[0]
            resolved = registry.resolve(repo, "agent", step["id"], step["revision"])
            # The planner can add request-specific prerequisites, such as the
            # core envelope skill, beyond an agent's static catalog entries.
            resolved["required_skills"] = [
                registry.resolve(skill["source"].partition("/")[0], "skill",
                                 skill["id"], skill["revision"])["workflow"]
                for skill in step["skills"]
            ]
            selected.append((resolved, step))
    except orchestrate.NoStudyIntent:
        mode = "catalog search"
        for repo, kind, name in search(registry, request, top):
            selected.append((registry.resolve(repo, kind, name), None))
    return mode, selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="the user's request, in their words")
    parser.add_argument("--top", type=int, default=5, help="candidates in a catalog search")
    recording = parser.add_mutually_exclusive_group()
    recording.add_argument("--receipt", default=workflow_receipt.DEFAULT_NAME,
                           help="receipt file to write (default %(default)s)")
    recording.add_argument("--no-receipt", action="store_true")
    recording.add_argument("--check-receipt", metavar="FILE",
                           help="compare public pack reads to the current route offline, without writing")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args()
    try:
        mode, selected = route(args.request, args.top)
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    rows, out = [], []
    # A study plan is a decision. A catalog search only offers candidates: the
    # first is the one to read, the others are listed so a poor match is visible.
    reading = selected if mode == "study plan" else selected[:1]
    for number, (resolved, step) in enumerate(selected):
        root = {**resolved["workflow"]}
        if mode == "study plan" or number == 0:
            rows.append((root, "selected"))
            rows.extend((skill, "required") for skill in resolved["required_skills"])
        else:
            rows.append((root, "candidate"))
        out.append({
            "id": root["id"], "kind": root["kind"], "source": origin(root["repo"]),
            "revision": root["revision"], "url": root["url"],
            "required_skills": [
                {"id": s["id"], "kind": s["kind"], "source": origin(s["repo"]), "url": s["url"]}
                for s in resolved["required_skills"]
            ],
            "handoff": step["handoff"] if step else None,
            "intake": step.get("intake") if step else None,
        })
    if not out:
        print("No pinned workflow matches. Search the upstream code or ask for the method reference.",
              file=sys.stderr)
        sys.exit(1)
    if args.check_receipt is not None:
        try:
            receipt = workflow_receipt.load(args.check_receipt, Registry(REFS))
            count = workflow_receipt.check_pack(receipt, args.request, mode, rows, REFS)
        except (OSError, ValueError, KeyError) as exc:
            parser.error(str(exc))
        print(json.dumps({"route": mode, "matched_pack_reads": count, "executed": False}))
        return
    if not args.no_receipt:
        try:
            workflow_receipt.write_route(args.receipt, args.request, mode, rows)
        except FileExistsError:
            parser.error("Receipt already exists. Use --receipt with a new filename or --no-receipt.")
        except OSError as exc:
            parser.error(str(exc))
    if args.json:
        print(json.dumps({"route": mode, "workflows": out}, indent=2))
        return
    print(f"Route for: {args.request}\nBasis: {mode}"
          + (" (candidates, not a decision)" if mode == "catalog search" else ""))
    for item in out:
        print(f"\n{item['kind']} {item['id']} [{item['source']}] @ {item['revision'][:7]}\n  {item['url']}")
        if item["handoff"]:
            print(f"  handoff: {item['handoff']}")
        if item["required_skills"]:
            print("  requires: " + ", ".join(s["id"] for s in item["required_skills"]))
    print("\nRead these before running the calculation (use the host's file or web tool if the command cannot fetch):")
    target = "--no-receipt" if args.no_receipt else "--receipt=" + shlex.quote(args.receipt)
    seen = set()
    for resolved, _ in reading:
        for row in [*resolved["required_skills"], resolved["workflow"]]:
            key = (row["repo"], row["kind"], row["id"])
            if key not in seen:
                seen.add(key)
                print(f"  python scripts/catalog.py --read {row['id']} --kind {row['kind']} --source {origin(row['repo'])} {target}")
    if mode != "study plan" and len(selected) > 1:
        print("The other candidates are listed in the receipt. Read one only if the first does not fit.")
    if not args.no_receipt:
        print(f"\nReceipt: {args.receipt} (updated by --read). Name the workflows you used and the ones you skipped in your answer.")


if __name__ == "__main__":
    main()
