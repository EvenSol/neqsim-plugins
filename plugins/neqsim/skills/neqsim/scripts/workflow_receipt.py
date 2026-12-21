"""Record which pinned agents and skills a study was routed to and which were read.

The receipt is a small JSON file. It states what the routing step selected and
what was actually opened, with the pinned revision and a SHA-256 of the text
that was read. It is evidence of reading, not of calculation or validation.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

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


def write_route(path, request, route, rows):
    """Create a receipt. `rows` is a list of (resolved row, role) pairs, deduplicated."""
    seen, workflows = set(), []
    for row, role in rows:
        key = (row["repo"], row["kind"], row["id"])
        if key not in seen:
            seen.add(key)
            workflows.append(entry(row, role))
    receipt = {
        "request": request,
        "route": route,
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "Reading a workflow is not evidence that a calculation ran or was validated.",
        "workflows": workflows,
    }
    Path(path).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def mark_read(path, row, sha256, origin):
    """Mark one workflow as read. Add it with role `other` if routing did not select it."""
    path = Path(path)
    receipt = json.loads(path.read_text(encoding="utf-8"))
    for item in receipt["workflows"]:
        if (item["repo"], item["kind"], item["id"]) == (row["repo"], row["kind"], row["id"]):
            break
    else:
        item = entry(row, "other")
        receipt["workflows"].append(item)
    item.update(read=True, sha256=sha256, read_from=origin, revision=row["revision"])
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt
