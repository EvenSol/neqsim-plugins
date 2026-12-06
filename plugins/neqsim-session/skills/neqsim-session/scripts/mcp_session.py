"""Start NeqSim's official Java MCP server over stdio in the current session."""

import argparse
import asyncio
import hashlib
import json
import os
import shutil
import sys
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

RELEASE = "3.30.0"
JAR_NAME = f"neqsim-mcp-server-{RELEASE}-runner.jar"
JAR_URL = f"https://github.com/equinor/neqsim/releases/download/v{RELEASE}/{JAR_NAME}"
SHA256 = "01d7c028d3bf1f42eaf7de0b3d13272dd00553d19225b4daa943c982512f9f7f"


def verified(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest() == SHA256


def resolve_jar():
    override = os.environ.get("NEQSIM_MCP_JAR")
    if override:
        jar = Path(override).expanduser().resolve(strict=True)
        if not jar.is_file():
            raise ValueError(f"Expected a JAR file: {jar}")
        return jar
    cache = Path(
        os.environ.get("NEQSIM_MCP_CACHE", Path.home() / ".cache/neqsim-session")
    )
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / JAR_NAME
    if target.exists() and verified(target):
        return target.resolve()
    with NamedTemporaryFile(dir=cache, delete=False) as temp:
        partial = Path(temp.name)
    try:
        with urlopen(JAR_URL, timeout=120) as source, partial.open("wb") as dest:
            shutil.copyfileobj(source, dest)
        if not verified(partial):
            raise ValueError(f"Release checksum mismatch for {JAR_NAME}")
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target.resolve()


@asynccontextmanager
async def open_session():
    """Reuse a single Java process across tool discovery and a complete study."""
    # Carry the configured NeqSim deployment policy into the SDK's minimal child environment.
    env = {
        key: value
        for key, value in os.environ.items()
        if key.startswith(("NEQSIM_", "QUARKUS_"))
        or key
        in ("JAVA_HOME", "JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "LANG", "LC_ALL")
    }
    env.setdefault("JAVA_TOOL_OPTIONS", "-Xms32m -Xmx384m -XX:ActiveProcessorCount=2")
    server = StdioServerParameters(
        env=env,
        command="java",
        args=[
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-Dquarkus.profile=stdio",
            "-Dquarkus.http.host=127.0.0.1",
            "-Dquarkus.http.port=0",
            "-jar",
            str(resolve_jar()),
        ],
    )
    async with (
        stdio_client(server) as streams,
        ClientSession(*streams, read_timeout_seconds=timedelta(minutes=2)) as session,
    ):
        await session.initialize()
        yield session


async def available_tools(session):
    tools = {}
    cursor = None
    while True:
        page = await session.list_tools(cursor=cursor)
        tools.update((tool.name, tool) for tool in page.tools)
        cursor = page.nextCursor
        if not cursor:
            return tools


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true")
    action.add_argument("--describe", metavar="TOOL")
    action.add_argument("--call", metavar="TOOL", help="read JSON arguments from stdin")
    args = parser.parse_args()
    async with open_session() as session:
        tools = await available_tools(session)
        if args.list:
            print(json.dumps(sorted(tools), indent=2))
            return 0
        name = args.describe or args.call
        if name not in tools:
            print(f"Tool unavailable: {name}", file=sys.stderr)
            return 2
        if args.describe:
            print(json.dumps(tools[name].inputSchema, indent=2))
            return 0
        response = await session.call_tool(name, json.load(sys.stdin))
        print(response.model_dump_json(by_alias=True, exclude_none=True))
        if response.isError:
            return 1
        for item in response.content:
            if item.type == "text":
                try:
                    payload = json.loads(item.text)
                except ValueError:
                    continue
                if isinstance(payload, dict) and payload.get("status") in (
                    "error",
                    "blocked",
                    "approval_required",
                ):
                    return 1
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
