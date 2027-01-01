"""Dependency-free CLI for the NeqSim MCP stdio server (Python 3.10+)."""

import argparse
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

# Hosts that set PYTHONSAFEPATH=1 (or run python -P) omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_session import (
    PROFILE_ERROR,
    PROFILE_QUERY,
    PROFILE_TOOL,
    RELEASE,
    SHA256,
    WHEEL_RELEASE,
    file_sha256,
    JAR_NAME,
    check_flash_fields,
    java_environment as java_environment,  # Re-export for the full-pack receiver.
    launch_profile,
    load_record,
    payloads_failed,
    require_active_profile,
    response_context,
    read_arguments,
    validate_arguments,
    resolve_jar,
    sdk_supported,
    stdio_launch,
    verified,
)


def client_version():
    """Prefer an installed manifest, retaining ZIP identity in a detached skill."""
    root = Path(__file__).resolve().parent.parent
    refs = root / "references"
    marker = refs / "session.json"
    manifest = root.parent.parent / "plugin.json"
    paths = [marker]
    if root.parent.name == "skills":
        paths.append(manifest)
    versions = set()
    for path in paths:
        if not path.exists():
            continue
        info = load_record(path.read_text(encoding="utf-8"))
        if not isinstance(info, dict) or info.get("name") != "neqsim":
            raise ValueError("Unexpected NeqSim session identity")
        version = info.get("version")
        if (
            not isinstance(version, str)
            or not version.strip()
            or version == "standalone"
        ):
            raise ValueError("Invalid NeqSim session version")
        if path == marker and info.get("source_revisions") != load_record(
            (refs / "sources.json").read_text(encoding="utf-8")
        ):
            raise ValueError("Session identity disagrees with source pins")
        versions.add(version)
    if len(versions) > 1:
        raise ValueError("Conflicting NeqSim session versions")
    return versions.pop() if versions else "standalone"


def runtime_path():
    override = os.environ.get("NEQSIM_MCP_JAR")
    if override:
        return Path(override).expanduser(), True
    return (
        Path(os.environ.get("NEQSIM_MCP_CACHE", Path.home() / ".cache/neqsim-session"))
        / JAR_NAME,
        False,
    )


def java_major(java):
    """Major version of the given Java, or None when it cannot be read."""
    try:
        shown = subprocess.run(
            [java, "-version"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.search(r'version "(\d+)(?:\.(\d+))?', shown.stderr + shown.stdout)
    if not found:
        return None
    major = int(found.group(1))
    return int(found.group(2) or 0) if major == 1 else major


def doctor(java):
    """Say what this host has and what is still needed, without starting the server."""
    from importlib.metadata import PackageNotFoundError, version

    launch_profile()
    path, trusted = runtime_path()
    usable = path.is_file() and (trusted or verified(path))
    major = java_major(java) if java else None
    try:
        wheel = version("neqsim")
    except PackageNotFoundError:
        wheel = None
    steps = []
    if not java:
        steps.append("Install Java 21 or newer and put it on PATH.")
    elif major is not None and major < 21:
        steps.append(f"Java {major} found. The runner needs Java 21 or newer.")
    if not usable:
        if trusted:
            steps.append("NEQSIM_MCP_JAR does not point to a runner JAR.")
        elif os.environ.get("NEQSIM_OFFLINE") == "1":
            steps.append(
                "Offline mode is on and no verified runner is cached. "
                "Cache the runner first or unset NEQSIM_OFFLINE."
            )
        else:
            steps.append(
                "The runner (about 95 MB) is downloaded from the NeqSim GitHub "
                "release and verified on the first call."
            )
    if wheel != WHEEL_RELEASE:
        steps.append(
            f"Optional, for the direct Python route: pip install neqsim=={WHEEL_RELEASE}"
            + (f" (found {wheel})." if wheel else ".")
        )
    java_ok = bool(java) and (major is None or major >= 21)
    report = {
        "release": RELEASE,
        "java": java,
        "java_version": major,
        "runner": str(path),
        "usable": usable,
        "ready": java_ok and usable,
        "neqsim_wheel": wheel,
        "python_mcp_sdk_required": False,
        "python_mcp_sdk_supported": sdk_supported(),
        "next_steps": steps,
    }
    return report


class StdioSession:
    def __init__(self, command, env=None, timeout=120):
        self.command, self.env, self.timeout = command, env, timeout
        self.messages = queue.Queue()
        self.seq = 0
        self.protocol = None

    def __enter__(self):
        self.verified_profile = None
        self.proc = subprocess.Popen(
            self.command,
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=None,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )

        def read():
            try:
                for line in self.proc.stdout:
                    try:
                        self.messages.put(load_record(line))
                    except json.JSONDecodeError:
                        print("Ignoring non-JSON server stdout", file=sys.stderr)
                    except ValueError as exc:
                        self.messages.put(exc)
                        return
            finally:
                self.messages.put(None)

        threading.Thread(target=read, daemon=True).start()
        try:
            result = self.request(
                "initialize",
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "neqsim",
                        "version": client_version(),
                    },
                },
            )
            self.protocol = result.get("protocolVersion")
            if self.protocol not in {
                "2024-11-05",
                "2025-03-26",
                "2025-06-18",
                "2025-11-25",
            }:
                raise RuntimeError(f"Unsupported MCP protocol: {self.protocol}")
            self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            expected = (self.env or {}).get("NEQSIM_MCP_PROFILE")
            if expected:
                reply = invoke(self, PROFILE_TOOL, PROFILE_QUERY)
                require_active_profile(reply, expected)
                self.verified_profile = expected
            return self
        except BaseException as exc:
            self.__exit__(None, None, None)
            if isinstance(exc, Exception) and (self.env or {}).get("NEQSIM_MCP_PROFILE"):
                raise RuntimeError(PROFILE_ERROR) from None
            raise

    def __exit__(self, *_):
        if self.proc.stdin:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        if self.proc.stdout:
            self.proc.stdout.close()

    def send(self, payload):
        self.proc.stdin.write(json.dumps(payload, allow_nan=False) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None):
        self.seq += 1
        ident = self.seq
        self.send(
            {"jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}}
        )
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                msg = self.messages.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError(f"MCP request timed out: {method}") from None
            if isinstance(msg, ValueError):
                raise RuntimeError("Invalid MCP JSON response") from msg
            if msg is None:
                raise RuntimeError(f"MCP server closed stdout during {method}")
            if not isinstance(msg, dict):
                continue
            if "method" in msg and "id" in msg:
                reply = {"jsonrpc": "2.0", "id": msg["id"]}
                if msg["method"] == "ping":
                    reply["result"] = {}
                else:
                    reply["error"] = {
                        "code": -32601,
                        "message": "Client method not supported",
                    }
                self.send(reply)
                continue
            if msg.get("id") != ident:
                continue
            if "error" in msg:
                raise RuntimeError(f"MCP {method}: {msg['error']}")
            return msg["result"]

    def tools(self):
        result, seen, cursor = {}, set(), None
        while True:
            page = self.request("tools/list", {"cursor": cursor} if cursor else {})
            result.update((tool["name"], tool) for tool in page["tools"])
            cursor = page.get("nextCursor")
            if not cursor:
                return result
            if cursor in seen:
                raise RuntimeError("Repeated MCP pagination cursor")
            seen.add(cursor)


def checked_payloads(response, *, batch=None, hydrate=None):
    """Parse the envelope once for both status checks and optional replay."""
    if response.get("isError"):
        return None
    payloads = [response.get("structuredContent")]
    for item in response.get("content", []):
        if item.get("type") == "text":
            try:
                payloads.append(load_record(item["text"]))
            except (json.JSONDecodeError, KeyError):
                continue
            except ValueError:
                return None
    return None if payloads_failed(payloads, batch=batch, hydrate=hydrate) else payloads


def engineering_failed(response, *, batch=None, hydrate=None):
    return checked_payloads(response, batch=batch, hydrate=hydrate) is None


def request_timeout():
    """Read the bundled client's per-request deadline before launching Java."""
    raw = os.environ.get("NEQSIM_MCP_TIMEOUT_SECONDS", "120")
    maximum = int(threading.TIMEOUT_MAX)
    if len(raw) <= len(str(maximum)) and raw.isascii() and raw.isdecimal():
        seconds = int(raw)
        if 0 < seconds <= maximum:
            return seconds
    raise ValueError(
        f"NEQSIM_MCP_TIMEOUT_SECONDS must be a whole number from 1 to {maximum}"
    )


def start(java, *, jar=None):
    timeout = request_timeout()
    jar = jar if jar is not None else resolve_jar()
    args, env = stdio_launch(jar)
    env.pop("NEQSIM_MCP_TIMEOUT_SECONDS", None)
    for key in ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME"):
        if key in os.environ:
            env[key] = os.environ[key]
    return StdioSession([java, *args], env, timeout=timeout)


def call(name, arguments, *, on_started=None, before_invoke=None):
    validate_arguments(name, arguments)
    java = shutil.which("java")
    if not java:
        raise FileNotFoundError("Java 21+ not found on PATH")
    with start(java) as session:
        # A teardown error can mask a discovery denial. End the startup
        # fallback window before inspecting the server's access decision.
        if on_started is not None:
            on_started()
        tools = session.tools()
        if name not in tools:
            raise RuntimeError("Tool unavailable or restricted")
        check_flash_fields(name, arguments, tools[name])
        if before_invoke is not None:
            before_invoke()
        return invoke(session, name, arguments)


def invoke(session, name, arguments):
    try:
        return session.request("tools/call", {"name": name, "arguments": arguments})
    except TimeoutError as exc:
        raise RuntimeError(
            f"MCP tools/call timed out after {session.timeout} s. "
            "The server may have processed the request. Do not retry automatically."
        ) from exc
    except (OSError, ImportError) as exc:
        raise RuntimeError(
            "MCP invocation failed. Do not retry automatically."
        ) from exc


def batch_chunks(arguments, size):
    """Plan disjoint calls before dispatch. Never split in response to failure."""
    encoded = isinstance(arguments["cases"], str)
    cases = load_record(arguments["cases"]) if encoded else arguments["cases"]
    for offset in range(0, len(cases), size):
        rows = cases[offset : offset + size]
        yield {
            "schema": "neqsim.runBatch.chunk.v1",
            # NeqSim 3.32.0 BatchRunner numbers rows from zero on each call.
            # Keep that response intact and record where the call started.
            "offset": offset,
            "total": len(cases),
            "arguments": dict(
                arguments, cases=json.dumps(rows, allow_nan=False) if encoded else rows
            ),
        }


def chunk_bytes(record):
    return (json.dumps(record, allow_nan=False, sort_keys=True) + "\n").encode("utf-8")


def capture_chunks(java, arguments, size, output):
    """One local server, one attempt per group, no partial output on failure."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    version = client_version()
    jar = resolve_jar()
    # resolve_jar already checked the cached release. Fingerprint a
    # trusted override separately instead of claiming the release digest.
    runner_digest = file_sha256(jar) if os.environ.get("NEQSIM_MCP_JAR") else SHA256
    digest = hashlib.sha256()
    with TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "sweep.jsonl"
        with staged.open("xb") as stream, start(java, jar=jar) as session:
            tools = session.tools()
            if "runBatch" not in tools:
                raise RuntimeError("MCP tool not advertised: runBatch")
            check_flash_fields("runBatch", arguments, tools["runBatch"])
            for count, record in enumerate(batch_chunks(arguments, size), 1):
                part = record["arguments"]
                response = invoke(session, "runBatch", part)
                if engineering_failed(response, batch=part):
                    raise RuntimeError(
                        f"Failed or incomplete runBatch at offset {record['offset']}. "
                        "Stopped without retry. No complete sweep saved."
                    )
                raw = chunk_bytes(dict(record, response=response))
                stream.write(raw)
                digest.update(raw)
        # Publish only after the server and file have both closed. A link
        # in the destination filesystem cannot replace a concurrent writer.
        os.link(staged, output)
    return {
        "operation": "captured",
        "route": "local-stdio",
        "plugin_version": version,
        "runner_sha256": runner_digest,
        "cases": record["total"],
        "chunks": count,
        "chunk_size": size,
        "artifact_sha256": digest.hexdigest(),
    }


def chunk_signature(payloads):
    """Fingerprint stable 3.32.0 output after batch envelope checks.

    BatchRunner and FlashRunner repeat data in compatibility fields.
    The client has already reconciled those copies. Compare the canonical
    rows including units, model provenance, review gates and warnings.
    Only the clock readings and order of the phase name list may vary.
    """
    payload = next(p for p in payloads if isinstance(p, dict))

    def stable(record):
        # BatchRunner repeats results in data and at the top level.
        # Keep a single checked copy, including legacy flat responses.
        fields = dict(record)
        data = dict(fields.pop("data", {}))
        for key in ("results", "summary", "flash", "fluid"):
            if key in data:
                fields[key] = data.pop(key)
        if data:
            # Preserve any extra fields without overwriting review metadata.
            fields["data"] = data
        fields.pop("results", None)
        if "flash" in fields:
            flash = dict(fields["flash"])
            if "phases" in flash:
                flash["phases"] = sorted(flash["phases"])
            fields["flash"] = flash
        provenance = dict(fields.get("provenance", {}))
        provenance.pop("timestamp", None)
        provenance.pop("computationTimeMs", None)
        fields["provenance"] = provenance
        return fields

    rows = payload.get("data", {}).get("results", payload.get("results"))
    return hashlib.sha256(chunk_bytes([stable(payload), *map(stable, rows)])).digest()


def replay_chunks(arguments, size, signatures):
    """Use only caller-supplied inputs and a verified local release."""
    java = shutil.which("java")
    if not java:
        raise RuntimeError("Java 21+ not found on PATH")
    jar = resolve_jar()
    if not verified(jar):
        raise ValueError("Replay requires the pinned NeqSim runner")
    with start(java, jar=jar) as session:
        tools = session.tools()
        if "runBatch" not in tools:
            raise RuntimeError("MCP tool not advertised: runBatch")
        check_flash_fields("runBatch", arguments, tools["runBatch"])
        for record, expected in zip(
            batch_chunks(arguments, size), signatures, strict=True
        ):
            part = record["arguments"]
            response = invoke(session, "runBatch", part)
            payloads = checked_payloads(response, batch=part)
            if payloads is None:
                raise RuntimeError(
                    f"Failed runBatch replay at offset {record['offset']}"
                )
            if chunk_signature(payloads) != expected:
                raise ValueError(f"Replay mismatch at offset {record['offset']}")


def check_chunks(arguments, size, path, expected, *, replay=False):
    """Check the whole transfer before any explicitly requested execution."""
    signatures = []
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for count, record in enumerate(batch_chunks(arguments, size), 1):
            raw = stream.readline()
            if not raw:
                raise ValueError("Incomplete sweep")
            digest.update(raw)
            saved = load_record(raw.decode("utf-8"))
            if not isinstance(saved, dict):
                raise ValueError("Expected a sweep record")
            response = saved.pop("response", None)
            # Unlike Python equality, canonical JSON distinguishes booleans
            # from integer offsets and numeric inputs.
            if chunk_bytes(saved) != chunk_bytes(record):
                raise ValueError("Sweep request or offset mismatch")
            if not isinstance(response, dict):
                raise ValueError("Expected an MCP response object")
            payloads = checked_payloads(response, batch=record["arguments"])
            if payloads is None:
                raise ValueError(
                    f"Invalid saved runBatch response at offset {record['offset']}"
                )
            if replay:
                # Bind the comparison to these exact bytes. Never reopen
                # the attachment or dispatch arguments taken from the file.
                signatures.append(chunk_signature(payloads))
        if stream.read(1):
            raise ValueError("Unexpected trailing sweep data")
    if digest.hexdigest() != expected.lower():
        raise ValueError("Sweep SHA-256 mismatch")
    receipt = {
        "operation": "transfer_checked",
        "executed": False,
        "cases": record["total"],
        "chunks": count,
        "chunk_size": size,
        "artifact_sha256": digest.hexdigest(),
    }
    if replay:
        replay_chunks(arguments, size, signatures)
        receipt.update(
            operation="replayed",
            executed=True,
            route="local-stdio",
            runner_sha256=SHA256,
        )
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    parser.add_argument("--mode", choices=("stable", "development"))
    group.add_argument("--serve", action="store_true", help="run the selected MCP stdio server")
    group.add_argument("--doctor", action="store_true")
    group.add_argument("--list", action="store_true")
    group.add_argument("--describe", metavar="TOOL")
    group.add_argument("--call", metavar="TOOL")
    group.add_argument(
        "--batch",
        metavar="TOOL",
        help="read a JSON array of argument objects from stdin and run them in "
        "one Java process; print one response per line in input order",
    )
    group.add_argument(
        "--verify-chunks",
        type=Path,
        help="check a downloaded runBatch JSONL against the original stdin request without Java",
    )
    group.add_argument(
        "--replay-chunks",
        type=Path,
        help="verify all groups, then explicitly repeat the original stdin sweep via local Java MCP",
    )
    parser.add_argument(
        "--runner-sha256", help="original runner digest for --replay-chunks"
    )
    parser.add_argument(
        "--chunk-size", type=int, help="cases per planned runBatch call"
    )
    parser.add_argument(
        "--output", type=Path, help="new local JSONL file for a chunked sweep"
    )
    parser.add_argument(
        "--sha256", help="original digest for sweep verification or replay"
    )
    parser.add_argument(
        "--input",
        type=Path,
        help="read the JSON arguments from this UTF-8 file, not stdin "
        "(for shells without input redirection, such as PowerShell)",
    )
    args = parser.parse_args()
    if args.mode and (args.verify_chunks or args.replay_chunks or args.doctor):
        parser.error("Use --list to check a mode. Doctor and replay refer to the bundled release.")
    if args.serve and not args.mode:
        parser.error("--serve requires --mode stable or development")
    if args.replay_chunks:
        if not args.runner_sha256 or args.runner_sha256.lower() != SHA256:
            parser.error("--replay-chunks requires the pinned sender --runner-sha256")
    elif args.runner_sha256 is not None:
        parser.error("--runner-sha256 requires --replay-chunks")
    if (
        args.verify_chunks
        or args.replay_chunks
        or args.chunk_size is not None
        or args.output
        or args.sha256 is not None
    ):
        if args.chunk_size is None or not 1 <= args.chunk_size <= 500:
            parser.error("Provide --chunk-size from 1 to 500")
        if args.verify_chunks or args.replay_chunks:
            if not args.sha256 or args.output:
                parser.error("Sweep verification requires --sha256 and no --output")
            receipt = check_chunks(
                read_arguments("runBatch", source=args.input),
                args.chunk_size,
                args.verify_chunks or args.replay_chunks,
                args.sha256,
                replay=args.replay_chunks is not None,
            )
            print(json.dumps(receipt))
            return 0
        if args.call != "runBatch" or not args.output or args.sha256 is not None:
            parser.error("Chunked capture requires --call runBatch and --output")
    if args.call or args.batch:
        arguments = read_arguments(
            args.call or args.batch, batch=bool(args.batch), source=args.input
        )
    java = shutil.which("java")
    if args.doctor:
        report = doctor(java)
        print(json.dumps(report))
        return 0 if report["ready"] else 2
    if not java:
        raise RuntimeError("Java 21+ not found on PATH")
    if args.mode:
        from runner_modes import activate
        activate(args.mode)
    if args.serve:
        launch, env = stdio_launch(resolve_jar())
        if os.name != "nt":
            os.execve(java, [java, *launch], env)
        return subprocess.call([java, *launch], env=env)
    if args.chunk_size is not None:
        receipt = capture_chunks(java, arguments, args.chunk_size, args.output)
        print(json.dumps(receipt))
        return 0
    with start(java) as session:
        tools = session.tools()
        if args.list:
            print(json.dumps(sorted(tools), indent=2))
            return 0
        name = args.describe or args.call or args.batch
        if name not in tools:
            raise ValueError(f"MCP tool not advertised: {name}")
        if args.describe:
            print(json.dumps(tools[name]["inputSchema"], indent=2))
            return 0
        # Validate the complete sweep against this server before case one.
        for index, case in enumerate(arguments if args.batch else [arguments], 1):
            try:
                check_flash_fields(name, case, tools[name])
            except ValueError as exc:
                if args.batch:
                    raise ValueError(f"Invalid case {index}: {exc}") from exc
                raise
        if args.batch:
            failed = False
            # Each case is sent once. A transport error stops the batch unreplayed.
            for case in arguments:
                response = invoke(session, name, case)
                print(json.dumps(response, ensure_ascii=False, allow_nan=False))
                failed = (
                    engineering_failed(response, **response_context(name, case))
                    or failed
                )
            return int(failed)
        response = invoke(session, name, arguments)
        print(json.dumps(response, ensure_ascii=False, allow_nan=False))
        return int(engineering_failed(response, **response_context(name, arguments)))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(
            json.dumps(
                {"status": "error", "stage": "mcp_start_or_call", "message": str(exc)}
            ),
            file=sys.stderr,
        )
        sys.exit(1)
