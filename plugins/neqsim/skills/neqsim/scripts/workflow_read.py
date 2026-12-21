"""Print the pinned text of one public agent or skill.

NEQSIM_PUBLIC_PACKS selects only rendered instructions from the matching
public distribution ZIP or its extracted root. Otherwise, first hit wins:
1. Local checkouts named in NEQSIM_WORKFLOW_ROOTS (os.pathsep separated). Each holds
   one directory per repository, as `neqsim`, `neqsim-community-agents`,
   `neqsim-community-skills`. A checkout that is a git repository must be on the pin.
2. A `workflows/` directory beside `references/`, if a build bundles one.
3. The cache `$NEQSIM_CACHE/workflows` (default `~/.cache/neqsim-session/workflows`).
4. https://raw.githubusercontent.com/equinor/<repo>/<pin>/<path>, saved to the cache.
   NEQSIM_OFFLINE=1 turns this off.

Nothing is copied into this repository. Pack text is the rendered distribution copy.
Other sources use the original repository layout.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.request
from zipfile import BadZipFile, ZipFile
import zlib

CHECKOUT_LOCATIONS = ("NEQSIM_WORKFLOW_ROOTS",)


class ReadError(Exception):
    pass


def _inside(base, target):
    base, target = base.resolve(), target.resolve()
    return base == target or base in target.parents


def _pin_ok(checkout, pin):
    if not (checkout / ".git").exists():
        return True  # a plain tree: its revision cannot be checked
    try:
        head = subprocess.check_output(
            ["git", "-C", str(checkout), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return False
    return head == pin


def _cache_dir():
    base = os.environ.get("NEQSIM_CACHE")
    root = Path(base) if base else Path.home() / ".cache" / "neqsim-session"
    return root / "workflows"


def pack_member(row):
    """The public builder renders agent instructions and flattens skill paths."""
    package = "neqsim" if row["repo"] == "neqsim" else "neqsim-community"
    name = row["id"]
    if row["kind"] == "agent":
        return f"{package}/agents/{name}.md"
    return f"{package}/skills/{name}/SKILL.md"


def _read_pack(root, row, refs):
    # Read only the selected workflow and its identity files. The trusted
    # session supplies lengths and hashes, never the user-selected archive.
    member = pack_member(row)
    names = ("sources.json", member.split("/")[0] + "/plugin.json", member)
    try:
        index = json.loads((refs / "public-pack.json").read_text(encoding="utf-8"))

        def checked(name, stream):
            size, expected = index[name]
            data = stream.read(size + 1)
            if len(data) != size or hashlib.sha256(data).hexdigest() != expected:
                raise ReadError(f"Unexpected public pack content for {name}")
            return data

        if root.is_dir():
            for name in names:
                path = root / name
                if not _inside(root, path) or not path.is_file():
                    raise ReadError(f"Missing or invalid public pack member {name}")
                with path.open("rb") as stream:
                    data = checked(name, stream)
        elif root.is_file():
            with ZipFile(root) as archive:
                entries = archive.namelist()
                for name in names:
                    if (entries.count(name) != 1
                            or archive.getinfo(name).file_size != index[name][0]):
                        raise ReadError(f"Missing or invalid public pack member {name}")
                    with archive.open(name) as stream:
                        data = checked(name, stream)
        else:
            raise ReadError("Expected a public pack ZIP or extracted directory.")
        return data.decode("utf-8"), f"public pack {member}"
    except (OSError, ValueError, RuntimeError, BadZipFile, KeyError, zlib.error) as exc:
        raise ReadError("Use the matching session and public pack from one build.") from exc


def read(row, refs):
    """Return (text, origin) for a resolved catalog row with `repo`, `path`, `revision`."""
    if "NEQSIM_PUBLIC_PACKS" in os.environ:
        location = os.environ["NEQSIM_PUBLIC_PACKS"]
        if not location.strip():
            raise ReadError("Expected a public pack ZIP or extracted directory.")
        return _read_pack(Path(location), row, refs)
    repo, path, pin = row["repo"], row["path"], row["revision"]
    for root in filter(None, os.environ.get("NEQSIM_WORKFLOW_ROOTS", "").split(os.pathsep)):
        checkout = Path(root) / repo
        candidate = checkout / path
        if candidate.is_file() and _inside(checkout, candidate) and _pin_ok(checkout, pin):
            return candidate.read_text(encoding="utf-8"), f"local checkout {checkout}"
    bundled = refs.parent / "workflows" / repo / path
    if bundled.is_file() and _inside(refs.parent / "workflows", bundled):
        return bundled.read_text(encoding="utf-8"), "bundled with the plugin"
    cache = _cache_dir() / repo / pin / path
    if cache.is_file() and _inside(_cache_dir(), cache):
        return cache.read_text(encoding="utf-8"), f"cache {cache}"
    url = f"https://raw.githubusercontent.com/equinor/{repo}/{pin}/{path}"
    if os.environ.get("NEQSIM_OFFLINE") == "1":
        raise ReadError(
            f"Offline and not found locally. Open {row['url']} with the host's web tool, "
            "or set NEQSIM_WORKFLOW_ROOTS to checkouts at the pinned revisions."
        )
    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            data = response.read()
    except (OSError, urllib.error.URLError) as exc:
        raise ReadError(
            f"Could not fetch {url}: {exc}. Open {row['url']} with the host's web tool, "
            "or set NEQSIM_WORKFLOW_ROOTS to checkouts at the pinned revisions."
        ) from exc
    text = data.decode("utf-8")
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(text, encoding="utf-8")
    return text, f"fetched {url}"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
