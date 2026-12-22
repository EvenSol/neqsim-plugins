"""Record which pinned agents and skills a study was routed to and which were read.

The receipt is a small JSON file. It states what the routing step selected and
what was actually opened, with the pinned revision and a SHA-256 of the text
that was read. It is evidence of reading, not of calculation or validation.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import workflow_read

DEFAULT_NAME = "workflow_receipt.json"


def entry(row, role):
    return {
        "id": row["id"],
        "kind": row["kind"],
        "repo": row["repo"],
        "path": row["path"],
        "revision": row["revision"],
        "url": row["url"],
        "role": role,
        "read": False,
        "sha256": None,
        "read_from": None,
    }


def _entries(rows):
    """Keep the first role when several steps need the same skill."""
    seen, workflows = set(), []
    for row, role in rows:
        key = (row["repo"], row["kind"], row["id"])
        if key not in seen:
            seen.add(key)
            workflows.append(entry(row, role))
    return workflows


def write_route(path, request, route, rows):
    receipt = {
        "request": request,
        "route": route,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Reading a workflow is not evidence that a calculation ran or was validated.",
        "workflows": _entries(rows),
    }
    Path(path).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field in workflow receipt")
    return result


def load(path, registry):
    """Reject mixed versions, including stale prerequisites, before a read."""
    receipt = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    if (not isinstance(receipt, dict) or not isinstance(receipt.get("request"), str)
            or receipt.get("route") not in ("study plan", "catalog search")
            or not isinstance(receipt.get("workflows"), list) or not receipt["workflows"]):
        raise ValueError("Invalid workflow receipt")
    seen = set()
    for item in receipt["workflows"]:
        if not isinstance(item, dict):
            raise ValueError("Invalid workflow entry")
        key = tuple(item.get(field) for field in ("repo", "kind", "id"))
        if not all(isinstance(value, str) for value in key) or key in seen:
            raise ValueError("Invalid or duplicate workflow identity")
        seen.add(key)
        row = registry.resolve(*key)["workflow"]
        if any(item.get(field) != row[field] for field in ("revision", "path", "url")):
            raise ValueError("Receipt differs from the pinned catalog. Route into a new file.")
    return receipt


def mark_read(path, receipt, row, sha256, origin):
    """Record a completed read without changing the original route or source."""
    for item in receipt["workflows"]:
        if (item["repo"], item["kind"], item["id"]) == (row["repo"], row["kind"], row["id"]):
            break
    else:
        item = entry(row, "other")
        receipt["workflows"].append(item)
    item.update(read=True, sha256=sha256, read_from=origin)
    Path(path).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def check_pack(receipt, request, route, rows, refs):
    """Compare a transferred receipt to this session without opening any receipt URLs."""
    expected = _entries(rows)
    actual = receipt["workflows"]
    if (receipt.get("request") != request or receipt.get("route") != route
            or len(actual) != len(expected)):
        raise ValueError("Receipt does not match the request and route")
    index = json.loads((refs / "public-pack.json").read_text(encoding="utf-8"))
    count = 0
    for item, wanted in zip(actual, expected, strict=True):
        if wanted["role"] != "candidate" or item.get("read") is True:
            member = workflow_read.pack_member(wanted)
            wanted.update(read=True, read_from="public pack " + member, sha256=index[member][1])
            count += 1
        # JSON numbers 0 and 1 compare equal to booleans in Python.
        if item.get("read") is not wanted["read"] or item != wanted:
            raise ValueError(f"Incomplete or mismatched public pack evidence for {wanted['id']}")
    return count
