"""Print the pinned text of one public agent or skill.

Lookup order, first hit wins:
1. Local checkouts named in NEQSIM_WORKFLOW_ROOTS (os.pathsep separated). Each holds
   one directory per repository, as `neqsim`, `neqsim-community-agents`,
   `neqsim-community-skills`. A checkout that is a git repository must be on the pin.
2. A `workflows/` directory beside `references/`, if a build bundles one.
3. The cache `$NEQSIM_CACHE/workflows` (default `~/.cache/neqsim-session/workflows`).
4. https://raw.githubusercontent.com/equinor/<repo>/<pin>/<path>, saved to the cache.
   NEQSIM_OFFLINE=1 turns this off.

Nothing is copied into this repository. The text is the file at the pinned commit,
not a summary.
"""

import hashlib
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.request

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


def read(row, refs):
    """Return (text, origin) for a resolved catalog row with `repo`, `path`, `revision`."""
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
