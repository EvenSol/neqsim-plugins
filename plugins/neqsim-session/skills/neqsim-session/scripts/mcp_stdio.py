"""Dependency-free CLI for the pinned NeqSim MCP stdio server (Python 3.10+)."""
import argparse
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

RELEASE = "3.31.0"
JAR_NAME = f"neqsim-mcp-server-{RELEASE}-runner.jar"
JAR_URL = f"https://github.com/equinor/neqsim/releases/download/v{RELEASE}/{JAR_NAME}"
SHA256 = "937959d051ab3689289839fc59e5f1d0595b6515d9966d9588220efc4141f20e"


def candidates():
    if os.environ.get("NEQSIM_MCP_JAR"):
        yield Path(os.environ["NEQSIM_MCP_JAR"]).expanduser(), True
        return
    yield Path(os.environ.get("NEQSIM_MCP_CACHE", str(Path.home() / ".cache/neqsim-session"))) / JAR_NAME, False
    yield Path(__file__).resolve().parent.parent / "runtime" / JAR_NAME, False


def valid(path, trusted=False):
    if not path.is_file():
        return False
    if trusted:
        return True  # Explicit, user-provided trusted runtime, as in the SDK helper.
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == SHA256


def resolve_jar():
    paths = list(candidates())
    for path, trusted in paths:
        if valid(path, trusted):
            return path.resolve()
    target, trusted = paths[0]
    if trusted:
        raise FileNotFoundError(f"NEQSIM_MCP_JAR not found: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        partial = Path(temp.name)
    try:
        with urlopen(JAR_URL, timeout=30) as src, partial.open("wb") as dest:
            shutil.copyfileobj(src, dest)
        if not valid(partial):
            raise ValueError("NeqSim release JAR checksum mismatch")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target.resolve()


class StdioSession:
    def __init__(self, command, env=None, timeout=120):
        self.command, self.env, self.timeout = command, env, timeout
        self.messages = queue.Queue()
        self.seq = 0
        self.protocol = None

    def __enter__(self):
        self.proc = subprocess.Popen(self.command, env=self.env, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=None, text=True,
                                     encoding="utf-8", bufsize=1)
        def read():
            try:
                for line in self.proc.stdout:
                    try:
                        self.messages.put(json.loads(line))
                    except ValueError:
                        print("Ignoring non-JSON server stdout", file=sys.stderr)
            finally:
                self.messages.put(None)
        threading.Thread(target=read, daemon=True).start()
        try:
            result = self.request("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                                 "clientInfo": {"name": "neqsim-session", "version": "0.1.3"}})
            self.protocol = result.get("protocolVersion")
            if self.protocol not in {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}:
                raise RuntimeError(f"Unsupported MCP protocol: {self.protocol}")
            self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            return self
        except BaseException:
            self.__exit__(None, None, None)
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
        self.send({"jsonrpc": "2.0", "id": ident, "method": method, "params": params or {}})
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                msg = self.messages.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise TimeoutError(f"MCP request timed out: {method}") from None
            if msg is None:
                raise RuntimeError(f"MCP server closed stdout during {method}")
            if not isinstance(msg, dict):
                continue
            if "method" in msg and "id" in msg:
                reply = {"jsonrpc": "2.0", "id": msg["id"]}
                if msg["method"] == "ping":
                    reply["result"] = {}
                else:
                    reply["error"] = {"code": -32601, "message": "Client method not supported"}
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


def engineering_failed(response):
    if response.get("isError"):
        return True
    payloads = [response.get("structuredContent")]
    for item in response.get("content", []):
        if item.get("type") == "text":
            try:
                payloads.append(json.loads(item["text"]))
            except (ValueError, KeyError):
                pass
    return any(isinstance(p, dict) and (p.get("status") in {"error", "blocked", "approval_required", "failed"}
                                        or p.get("converged") is False or p.get("success") is False)
               for p in payloads)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--doctor", action="store_true")
    group.add_argument("--list", action="store_true")
    group.add_argument("--describe", metavar="TOOL")
    group.add_argument("--call", metavar="TOOL")
    args = parser.parse_args()
    java = shutil.which("java")
    if args.doctor:
        print(json.dumps({"release": RELEASE, "java": java, "python": sys.version.split()[0],
                          "runtime_candidates": [{"path": str(p), "usable": valid(p, t)} for p,t in candidates()],
                          "python_mcp_sdk_required": False}, indent=2))
        return 0 if java and any(valid(p,t) for p,t in candidates()) else 2
    if not java:
        raise RuntimeError("Java 21+ not found on PATH")
    jar = resolve_jar()
    env = {k: v for k, v in os.environ.items() if k.startswith(("NEQSIM_", "QUARKUS_")) or k in ("JAVA_HOME", "JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "LANG", "LC_ALL", "PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME")}
    env.setdefault("JAVA_TOOL_OPTIONS", "-Xms32m -Xmx384m -XX:ActiveProcessorCount=2")
    command = [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dquarkus.profile=stdio",
               "-Dquarkus.http.host=127.0.0.1", "-Dquarkus.http.port=0", "-jar", str(jar)]
    with StdioSession(command, env) as session:
        tools = session.tools()
        if args.list:
            print(json.dumps(sorted(tools), indent=2))
            return 0
        name = args.describe or args.call
        if name not in tools:
            raise ValueError(f"MCP tool not advertised: {name}")
        if args.describe:
            print(json.dumps(tools[name]["inputSchema"], indent=2))
            return 0
        response = session.request("tools/call", {"name": name, "arguments": json.load(sys.stdin)})
        print(json.dumps(response, ensure_ascii=False, allow_nan=False))
        return int(engineering_failed(response))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(json.dumps({"status": "error", "stage": "mcp_start_or_call", "message": str(exc)}), file=sys.stderr)
        sys.exit(1)
