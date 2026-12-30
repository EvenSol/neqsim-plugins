"""Resolve public workflow identities offline, without importing the workflows."""

import csv
import json
import re

CORE = "neqsim"
AGENTS = "neqsim-community-agents"
SKILLS = "neqsim-community-skills"

# Explicit cross-repository requirements in the pinned public catalog. A new
# same-named community skill must not change these bindings on upgrade.
CORE_REQUIREMENTS = {
    (AGENTS, "continuous-task-improvement-agent"): {
        "neqsim-continuous-task-improvement",
        "neqsim-model-calibration-and-data-reconciliation",
    },
    (AGENTS, "control-authority-agent"): {
        "neqsim-technical-document-reading",
        "neqsim-plant-data",
    },
    (AGENTS, "heat-exchanger-condition-agent"): {
        "neqsim-technical-document-reading",
        "neqsim-plant-data",
    },
    (AGENTS, "near-well-injectivity-agent"): {"neqsim-api-patterns"},
    (AGENTS, "process-plant-3d-design-agent"): {"neqsim-plant-layout-study"},
    (AGENTS, "reservoir-souring-agent"): {"neqsim-production-chemistry"},
    (AGENTS, "vfp-lift-curve-agent"): {"neqsim-vfp-lift-curves", "neqsim-api-patterns"},
    (SKILLS, "neqsim-integrated-well-planning"): {"neqsim-agent-handoff"},
}


def required_repo(row, name):
    if row["repo"] == CORE or name in CORE_REQUIREMENTS.get(
        (row["repo"], row["id"]), ()
    ):
        return CORE
    return SKILLS


class Registry:
    def __init__(self, refs):
        self.pins = json.loads((refs / "sources.json").read_text(encoding="utf-8"))
        if set(self.pins) != {CORE, AGENTS, SKILLS} or not all(
            isinstance(pin, str) and re.fullmatch("[0-9a-f]{40}", pin)
            for pin in self.pins.values()
        ):
            raise ValueError("Expected three public source commit hashes")
        self.metadata = json.loads(
            (refs / "workflows.json").read_text(encoding="utf-8")
        )
        self.index = {}
        with (refs / "catalog.tsv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                identity = row["repo"], row["kind"], row["id"]
                if identity in self.index:
                    raise ValueError(f"Duplicate workflow identity: {identity}")
                self.index[identity] = row

    def resolve(self, repo, kind, name, revision=None):
        """Resolve an exact root and its mandatory skills in prerequisite order."""
        if repo not in self.pins or (
            revision is not None and revision != self.pins[repo]
        ):
            raise ValueError(f"Unpinned source or revision for {repo}")
        ordered = {}
        visiting = set()

        def visit(identity):
            if identity in visiting:
                raise ValueError(f"Cyclic skill dependency: {identity}")
            if identity in ordered:
                return
            owner, category, identifier = identity
            row = self.index.get(identity)
            if row is None:
                raise ValueError(f"Missing {category}: {owner}/{identifier}")
            key = owner + "/" + row["path"]
            meta = self.metadata.get(key)
            if meta is None or meta.get("missing_required_skills"):
                raise ValueError(f"Unavailable workflow: {key}")
            visiting.add(identity)
            for child in meta.get("required_skills", []):
                visit((required_repo(row, child), "skill", child))
            visiting.remove(identity)
            pin = self.pins[owner]
            ordered[identity] = {
                **row,
                "revision": pin,
                "calculation_basis": meta.get("calculation_basis"),
                "url": f"https://github.com/equinor/{owner}/blob/{pin}/{row['path']}",
            }

        root = (repo, kind, name)
        visit(root)
        return {
            "workflow": ordered.pop(root),
            "required_skills": list(ordered.values()),
        }
