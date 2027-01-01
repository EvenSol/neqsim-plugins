"""Build the session ZIP and full public plugin packs from pinned NeqSim checkouts."""

import argparse
import csv
import hashlib
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import yaml

ROOT = Path(__file__).resolve().parents[1]
SESSION = ROOT / "plugins/neqsim"
REFERENCES = SESSION / "skills/neqsim/references"
RUNNER_SCRIPTS = ("mcp_stdio.py", "mcp_session.py", "runner_modes.py", "_runtime_release.py")


def source_repos(workspace, fetch):
    revisions = json.loads((REFERENCES / "sources.json").read_text())
    public_sources = {"neqsim", "neqsim-community-agents", "neqsim-community-skills"}
    if set(revisions) != public_sources:
        raise SystemExit(
            "Expected only the three public NeqSim repositories in sources.json"
        )
    repos = {}
    for name, revision in revisions.items():
        repo = workspace / name
        if fetch and not repo.exists():
            repo.mkdir(parents=True)
            subprocess.run(["git", "-C", repo, "init", "--quiet"], check=True)
            url = f"https://github.com/equinor/{name}.git"
            subprocess.run(
                ["git", "-C", repo, "fetch", "--depth", "1", url, revision], check=True
            )
            subprocess.run(
                ["git", "-C", repo, "checkout", "--quiet", "--detach", "FETCH_HEAD"],
                check=True,
            )
        head = subprocess.check_output(
            ["git", "-C", repo, "rev-parse", "HEAD"], text=True
        ).strip()
        if head != revision:
            raise SystemExit(f"{name}: expected {revision}, found {head}")
        repos[name] = repo
    return repos


def catalog_text(builder, repos):
    rows = []
    for name, skills, agents in [
        ("neqsim", ".github/skills", ".github/agents"),
        ("neqsim-community-agents", None, "agents"),
        ("neqsim-community-skills", "skills", None),
    ]:
        repo = repos[name]
        if skills:
            for key, folder in builder.iter_skills([repo / skills]):
                rows.append(
                    (
                        "skill",
                        key,
                        name,
                        (folder / "SKILL.md").relative_to(repo).as_posix(),
                    )
                )
        if agents:
            for key, path in builder.iter_agents([repo / agents]):
                rows.append(("agent", key, name, path.relative_to(repo).as_posix()))
    stream = io.StringIO()
    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
    writer.writerow(["kind", "id", "repo", "path"])
    writer.writerows(sorted(rows))
    return stream.getvalue()


def zip_tree(folder, archive):
    with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(folder))


def add_claude_package(package):
    """Render native subagents using portable identity and the upstream workflow body."""
    manifest = json.loads((package / "plugin.json").read_text())
    metadata = {
        key: manifest[key] for key in ("name", "description", "version", "license")
    }
    config = package / ".claude-plugin"
    config.mkdir()
    (config / "plugin.json").write_text(json.dumps(metadata, indent=2) + "\n")
    agents = package / "agents"
    agents.mkdir()
    for source in sorted((package / "com.github.copilot/agents").glob("*.agent.md")):
        _, header, body = source.read_text(encoding="utf-8").split("---\n", 2)
        original = yaml.safe_load(header)
        key = source.name.removesuffix(".agent.md")
        fields = {"name": key, "description": original["description"]}
        required = original.get("required_skills") or []
        if required:
            body = "\nRequired NeqSim skills: " + ", ".join(required) + ".\n" + body
        (agents / f"{key}.md").write_text(
            "---\n" + yaml.safe_dump(fields, sort_keys=False) + "---\n" + body,
            encoding="utf-8",
        )
    if (package / "mcp.json").exists():
        config = json.loads((package / "mcp.json").read_text())["mcpServers"]["neqsim"]
        args = [
            arg.replace("${PLUGIN_ROOT}", "${CLAUDE_PLUGIN_ROOT}")
            for arg in config["args"]
        ]
        (package / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"neqsim": {**config, "args": args}}}, indent=2)
            + "\n"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=ROOT.parent)
    parser.add_argument(
        "--fetch",
        action="store_true",
        help="fetch missing checkouts at the locked commits",
    )
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--refresh-index",
        action="store_true",
        help="update the tracked discovery index",
    )
    args = parser.parse_args()
    repos = source_repos(args.workspace.resolve(), args.fetch)
    # The upstream builder enumerates sibling skill roots, even with --only.
    # Use fresh pinned trees so private siblings and local overlays are invisible.
    with TemporaryDirectory() as workspace:
        build(
            args,
            isolate_sources(
                repos,
                Path(workspace),
                json.loads((REFERENCES / "sources.json").read_text()),
            ),
        )


def isolate_sources(repos, workspace, revisions):
    isolated = {}
    for name, repo in repos.items():
        dest = workspace / name
        revision = revisions[name]
        subprocess.run(
            ["git", "init", "--quiet", dest],
            check=True,
        )
        subprocess.run(
            ["git", "-C", dest, "fetch", "--quiet", "--depth=1", repo, revision],
            check=True,
        )
        subprocess.run(
            ["git", "-C", dest, "checkout", "--quiet", "--detach", revision], check=True
        )
        isolated[name] = dest
    return isolated


def write_session_identity(session, manifest):
    """Keep the ZIP release and its pins together in skill-only installations."""
    refs = session / "skills/neqsim/references"
    identity = {
        "name": manifest["name"],
        "version": manifest["version"],
        "source_revisions": json.loads(
            (refs / "sources.json").read_text(encoding="utf-8")
        ),
    }
    (refs / "session.json").write_text(
        json.dumps(identity, indent=2) + "\n", encoding="utf-8"
    )


def index_public_pack(session, full, rows, excluded):
    """Bind each rendered workflow to the session without bundling a second copy."""
    from workflow_read import pack_member

    names = [
        "sources.json", "neqsim/plugin.json", "neqsim-community/plugin.json",
        "neqsim/mcp.json", "neqsim/servers/NeqsimMcpLauncher.java",
        "neqsim/servers/neqsim-mcp-server.properties",
        *(f"neqsim/servers/{name}" for name in RUNNER_SCRIPTS),
    ]
    # Case 01 also consumes the Copilot rendering and two Python packages.
    # Pin their bytes in the session without bundling the code a second time.
    names.append("neqsim-community/com.github.copilot/agents/pvt-agent.agent.md")
    for skill in ("neqsim-fluid-quality-check", "neqsim-thermoml-experimental-data"):
        source = full / "neqsim-community/skills" / skill / "src"
        names.extend(path.relative_to(full).as_posix() for path in source.rglob("*.py"))
    for row in rows:
        if row["repo"] == "neqsim-community-agents" and row["id"] in excluded:
            continue
        names.append(pack_member(row))
    index = {}
    for name in names:
        data = (full / name).read_bytes()
        index[name] = [len(data), hashlib.sha256(data).hexdigest()]
    target = session / "skills/neqsim/references/public-pack.json"
    target.write_text(json.dumps(index, sort_keys=True) + "\n", encoding="utf-8")


def build_gas_water_study(stage):
    """Package the two validated public archives and only the study's source files."""
    with ZipFile(stage / "neqsim-gas-water-study.zip", "w") as kit:
        for name in ("neqsim.zip", "neqsim-public-packs.zip"):
            kit.write(stage / name, "dist/" + name)
        for path in (
            "LICENSE",
            "benchmarks/gas-water-study.md",
            "benchmarks/gas_water.py",
            "benchmarks/pvt_hold.py",
            "tests/FlashReference.java",
            "tests/full_pack_replay.py",
        ):
            source = ROOT / path
            if source.resolve() != ROOT.resolve() / path:
                raise ValueError(f"Study source must not be a symlink: {path}")
            kit.write(source, "README.md" if path.endswith(".md") else path)


def build(args, repos):
    devtools = repos["neqsim"] / "devtools"
    sys.path.insert(0, str(devtools))
    import build_agent_plugin as builder

    index_file = REFERENCES / "catalog.tsv"
    catalog = catalog_text(builder, repos)
    if args.refresh_index:
        index_file.write_text(catalog, encoding="utf-8")
    if index_file.read_text(encoding="utf-8") != catalog:
        raise SystemExit(
            "Catalog differs from pinned sources. Run with --refresh-index."
        )
    # Keep descriptions separate so the existing TSV remains compatible.
    metadata = {}
    for row in csv.DictReader(io.StringIO(catalog), delimiter="\t"):
        path = repos[row["repo"]] / row["path"]
        fields = builder.af.parse_frontmatter(path.read_text(encoding="utf-8"))
        metadata[row["repo"] + "/" + row["path"]] = {
            key: fields[key]
            for key in ("description", "calculation_basis", "required_skills", "context_skills")
            if fields.get(key)
        }
    sys.path.insert(0, str(SESSION / "skills/neqsim/scripts"))
    from _runtime_release import RELEASE
    from workflow_registry import required_repo

    # Discover every pinned source, but never install a native agent whose
    # mandatory skills are absent. Only the temporary source trees are staged.
    rows = list(csv.DictReader(io.StringIO(catalog), delimiter="\t"))
    available = {(row["repo"], row["id"]) for row in rows if row["kind"] == "skill"}
    skill_names = {name for _, name in available}
    excluded = {}
    for row in rows:
        key = row["repo"] + "/" + row["path"]
        info = metadata[key]
        missing = sorted(
            name
            for name in info.get("required_skills", [])
            if (required_repo(row, name), name) not in available
        )
        if row["repo"] != "neqsim-community-agents":
            if missing:
                raise SystemExit(f"Missing pinned skills for {key}: {missing}")
            continue
        if missing:
            info["missing_required_skills"] = missing
        context = sorted(set(info.get("context_skills", [])) - skill_names)
        if context:
            info["missing_context_skills"] = context
        if "missing_required_skills" in info:
            excluded[row["id"]] = info["missing_required_skills"]
            print("Withholding", row["id"], "missing", excluded[row["id"]])
            source = repos[row["repo"]] / row["path"]
            source.rename(source.with_suffix(".unavailable"))
    descriptions = REFERENCES / "workflows.json"
    encoded = json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.refresh_index:
        descriptions.write_text(encoded, encoding="utf-8")
    if (
        not descriptions.is_file()
        or descriptions.read_text(encoding="utf-8") != encoded
    ):
        raise SystemExit(
            "Workflow details differ from pinned sources. Run with --refresh-index."
        )
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        session = stage / "neqsim"
        shutil.copytree(
            SESSION,
            session,
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc",
                "*.sqlite",
                "*.sqlite3",
                "*.db",
                "*.sqlite-*",
                "*.sqlite3-*",
                "*.db-*",
            ),
        )
        # Older ZIP importers read presentation metadata from the Codex manifest.
        manifest = json.loads((session / "plugin.json").read_text())
        write_session_identity(session, manifest)
        compatibility = {
            key: manifest[key] for key in ("name", "version", "description", "license")
        }
        compatibility["skills"] = "./skills/"
        compatibility["interface"] = manifest["extensions"]["com.openai"]["interface"]
        codex = session / ".codex-plugin"
        codex.mkdir()
        (codex / "plugin.json").write_text(
            json.dumps(compatibility, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        # Derive Claude identity from the same canonical manifest as Codex.
        # A stale tracked compatibility manifest must not leak into a release ZIP.
        claude = session / ".claude-plugin"
        metadata = json.loads((claude / "plugin.json").read_text())
        (claude / "plugin.json").write_text(
            json.dumps(
                {
                    **metadata,
                    **{
                        key: manifest[key]
                        for key in ("name", "version", "description", "license")
                    },
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        shutil.copy2(ROOT / "LICENSE", session / "LICENSE")

        full = stage / "full"
        subprocess.run(
            [
                sys.executable,
                devtools / "build_agent_plugin.py",
                "--out",
                full,
                "--mcp-version",
                RELEASE,
                "--set-version",
                manifest["version"],
                "--only",
                "neqsim",
                "neqsim-community",
            ],
            check=True,
        )
        (full / "unavailable-agents.json").write_text(
            json.dumps(excluded, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        packages = {p.parent.name for p in full.glob("*/plugin.json")}
        if packages != {"neqsim", "neqsim-community"}:
            raise SystemExit(f"Incomplete public package build: {packages}")
        # The upstream builder stages from a fresh directory. Verify its output before archiving.
        subprocess.run(
            [sys.executable, devtools / "validate_agent_plugin.py", full], check=True
        )
        catalog = json.loads((full / "marketplace.json").read_text())
        if {p["name"] for p in catalog["plugins"]} != packages:
            raise SystemExit("Marketplace includes unexpected packages")
        for package in packages:
            shutil.copy2(ROOT / "LICENSE", full / package / "LICENSE")
            add_claude_package(full / package)
        github_market = full / ".github/plugin"
        github_market.mkdir(parents=True)
        catalog.pop("$schema", None)
        catalog["name"] = "neqsim-public"
        for path in (
            full / "marketplace.json",
            full / ".claude-plugin/marketplace.json",
            github_market / "marketplace.json",
        ):
            path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")
        shutil.copy2(REFERENCES / "sources.json", full / "sources.json")
        # Optional Python stdio entry point for hosts that select a moving runner.
        for filename in RUNNER_SCRIPTS:
            shutil.copy2(session / "skills/neqsim/scripts" / filename,
                         full / "neqsim/servers" / filename)
        index_public_pack(session, full, rows, excluded)
        zip_tree(session, stage / "neqsim.zip")
        zip_tree(full, stage / "neqsim-public-packs.zip")
        build_gas_water_study(stage)
        for name in (
            "neqsim.zip",
            "neqsim-public-packs.zip",
            "neqsim-gas-water-study.zip",
        ):
            shutil.copyfile(stage / name, args.out / name)


if __name__ == "__main__":
    main()
