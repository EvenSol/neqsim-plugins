"""Synthetic extension contract. The host must supply a trusted identity and authorization."""

import csv
import json
import math
from pathlib import Path


def resolve(manifest, references, tenant, permissions):
    if tenant != manifest["namespace"] or "study" not in permissions:
        raise PermissionError("Study unavailable")
    if manifest["schema"] != 1 or manifest["route"] != "local":
        raise ValueError("Unsupported extension schema or route")
    pins = json.loads((references / "sources.json").read_text())
    with (references / "catalog.tsv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    selected = {}
    for repo, kind, name, revision in manifest["public"]:
        if not revision or pins.get(repo) != revision:
            raise ValueError("Incompatible public revision")
        matches = [
            r for r in rows if (r["repo"], r["kind"], r["id"]) == (repo, kind, name)
        ]
        if len(matches) != 1 or name in selected:
            raise ValueError("Missing or ambiguous dependency")
        selected[name] = matches[0]["path"]
    if (
        set(selected) != {"pvt-agent", "neqsim-fluid-quality-check"}
        or manifest["private_skill"] != "feed-mapper"
        or manifest["agent"] != "wet-gas-study"
    ):
        raise ValueError("Unexpected workflow")
    return selected


def run(manifest, references: Path, tenant, permissions, record, calculate):
    """Map synthetic company units into a local NeqSim calculation."""
    dependencies = resolve(manifest, references, tenant, permissions)
    from importlib.metadata import version
    from fluid_quality_check import FluidQualityChecker

    if version("neqsim") != manifest["engine"]:
        raise ValueError("Engine version mismatch")
    release = manifest.get("release", "1.0.0")
    if release not in ("1.0.0", "1.1.0"):
        raise ValueError("Unsupported mapper release")
    if release == "1.1.0" and set(record) == {"CH4_pct", "H2O_pct", "bara", "degC"}:
        record = dict(record)
        absolute = record.pop("bara")
        if type(absolute) not in (int, float):
            raise ValueError("Invalid absolute pressure")
        record["kPa_abs"] = absolute * 100
    if set(record) != {"CH4_pct", "H2O_pct", "kPa_abs", "degC"}:
        raise ValueError("Expected the exact site schema")
    if not all(type(v) in (int, float) and math.isfinite(v) for v in record.values()):
        raise ValueError("Invalid site values")
    feed = {"methane": record["CH4_pct"] / 100, "water": record["H2O_pct"] / 100}
    if not FluidQualityChecker(required_components=tuple(feed)).check(feed).is_usable:
        raise ValueError("Invalid feed")
    # Keep the fixed demonstration case explicit. Never ignore incompatible site data.
    if record["kPa_abs"] != 4000 or feed != {"methane": 0.9, "water": 0.1}:
        raise ValueError("Outside the public lab basis")
    if not 20 <= record["degC"] <= 30:
        raise ValueError("Outside the lab temperature range")
    result = calculate(record["degC"] + 273.15)
    if "release-report" not in permissions:
        return {"status": "approval_required"}
    return {"status": "reviewed", "dependencies": dependencies, "result": result}
