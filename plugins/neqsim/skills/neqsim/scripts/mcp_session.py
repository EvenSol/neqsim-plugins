"""Start NeqSim's official Java MCP server over stdio in the current session."""

import argparse
import asyncio
import hashlib
import json
import math
import os
import shutil
import sys
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

RELEASE = "3.31.0"
JAR_NAME = f"neqsim-mcp-server-{RELEASE}-runner.jar"
JAR_URL = f"https://github.com/equinor/neqsim/releases/download/v{RELEASE}/{JAR_NAME}"
SHA256 = "937959d051ab3689289839fc59e5f1d0595b6515d9966d9588220efc4141f20e"
SDK_VERSION = "1.29.0"


def sdk_supported():
    """True only when the installed Python MCP SDK shares the tested major version.

    A host may preinstall another major release whose client API differs. The
    bundled standard-library client in mcp_stdio.py is used in that case.
    """
    from importlib.metadata import PackageNotFoundError, version

    try:
        installed = version("mcp")
    except PackageNotFoundError:
        return False
    return installed.split(".")[0] == SDK_VERSION.split(".")[0]


def verified(path):
    with path.open("rb") as file:
        digest = hashlib.sha256()
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest() == SHA256


class OfflineRunnerMissing(FileNotFoundError):
    """No cached release in offline mode. No server or tool has started."""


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
    if os.environ.get("NEQSIM_OFFLINE") == "1":
        if target.exists() or target.is_symlink():
            raise ValueError("Offline runner checksum mismatch")
        raise OfflineRunnerMissing(
            "Offline mode requires a cached verified runner or NEQSIM_MCP_JAR"
        )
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


def java_environment():
    # Carry the configured NeqSim deployment policy into the SDK's minimal child environment.
    env = {
        key: value
        for key, value in os.environ.items()
        if (
            key.startswith(("NEQSIM_", "QUARKUS_"))
            and not key.startswith("NEQSIM_HOSTED_")
        )
        or key
        in ("JAVA_HOME", "JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "LANG", "LC_ALL")
    }
    env.setdefault("JAVA_TOOL_OPTIONS", "-Xms32m -Xmx384m -XX:ActiveProcessorCount=2")
    return env


@asynccontextmanager
async def open_session():
    """Reuse a single Java process across tool discovery and a complete study."""
    if not sdk_supported():
        raise ImportError(
            f"open_session needs the Python MCP SDK mcp=={SDK_VERSION} (same major "
            "version). Install it in a virtual environment or use mcp_stdio.py, "
            "which needs no SDK."
        )
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    env = java_environment()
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
    seen = set()
    while True:
        page = await session.list_tools(cursor=cursor)
        tools.update((tool.name, tool) for tool in page.tools)
        cursor = page.nextCursor
        if not cursor:
            return tools
        if cursor in seen:
            raise RuntimeError("Repeated MCP pagination cursor")
        seen.add(cursor)


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true")
    action.add_argument("--describe", metavar="TOOL")
    action.add_argument("--call", metavar="TOOL", help="read JSON arguments from stdin")
    args = parser.parse_args()
    if args.call:
        try:
            arguments = read_arguments(args.call)
        except ValueError as exc:
            parser.error(str(exc))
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
        try:
            check_flash_fields(name, arguments, tools[name])
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        response = await session.call_tool(name, arguments)
        print(response.model_dump_json(by_alias=True, exclude_none=True))
        return int(response_failed(response))


def load_record(text):
    """Do not let a later JSON key erase a failed status or a unit."""

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = value
        return result

    def invalid(_):
        raise ValueError("Nonfinite JSON constant")

    def finite(raw):
        number = float(raw)
        if not math.isfinite(number):
            invalid(raw)
        return number

    return json.loads(
        text, object_pairs_hook=unique, parse_constant=invalid, parse_float=finite
    )


def validate_arguments(name, arguments):
    """Preserve wire values. Never choose between two competing flash inputs."""
    if not isinstance(arguments, dict):
        raise ValueError("Expected JSON object arguments")
    if name == "runFlash" and "components" in arguments:
        # The runner permits an object or its JSON string representation.
        feed = arguments["components"]
        if isinstance(feed, str):
            feed = load_record(feed)
        if not isinstance(feed, dict):
            raise ValueError("Expected a JSON object for runFlash components")
        # NeqSimTools.runFlash advertises mole fractions. FlashRunner adds
        # component amounts, so a partial feed can otherwise be silently
        # rescaled. Match the total tolerance of the pinned community
        # neqsim-fluid-quality-check (FluidQualityChecker.__init__). Leave
        # species resolution and the engineering assessment to their owners.
        if not feed or any(not isinstance(k, str) or not k.strip() for k in feed):
            raise ValueError("Expected named runFlash components")
        if any(type(x) not in (int, float) or not 0 <= x <= 1 for x in feed.values()):
            raise ValueError("Expected numeric mole fractions from 0 to 1")
        if abs(math.fsum(feed.values()) - 1.0) > 1e-6:
            raise ValueError(
                "Mole fractions must sum to 1 within 1e-6. Check the feed basis."
            )


def check_flash_fields(name, arguments, tool):
    """Check the discovered runFlash signature before sending any tool calls.

    The 3.31.0 MCP binding can ignore extra fields such as mixingRule.
    Use the actual discovery result so a newer runner can advertise more
    options. Do not strip a field or silently substitute the server default.
    """
    if name != "runFlash":
        return
    schema = tool.get("inputSchema") if isinstance(tool, dict) else tool.inputSchema
    properties = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(properties, dict) or not properties:
        raise ValueError("Cannot check runFlash fields without an input schema")
    unknown = arguments.keys() - properties.keys()
    if unknown:
        raise ValueError(
            "Fields not advertised by runFlash: " + ", ".join(sorted(unknown))
        )
    missing = set(schema.get("required", ())) - arguments.keys()
    if missing:
        raise ValueError(
            "Missing required runFlash fields: " + ", ".join(sorted(missing))
        )
    for key, value in arguments.items():
        kind = properties[key].get("type")
        if kind == "number" and (
            type(value) not in (int, float)
            or (isinstance(value, float) and not math.isfinite(value))
        ):
            raise ValueError(f"Expected a finite number for runFlash field {key}")
        if kind == "string" and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"Expected text for runFlash field {key}")


def read_arguments(name, *, batch=False):
    """Check all stdin arguments before starting a server or dispatching case one."""
    data = load_record(sys.stdin.read())
    if batch:
        if not isinstance(data, list) or not data:
            raise ValueError(
                "--batch expects a nonempty JSON array of argument objects"
            )
        for index, case in enumerate(data, start=1):
            try:
                validate_arguments(name, case)
            except ValueError as exc:
                raise ValueError(f"Invalid case {index}: {exc}") from exc
    else:
        validate_arguments(name, data)
    return data


def response_failed(response):
    """Preserve the envelope but signal explicit engineering failures to callers."""
    if response.isError:
        return True
    payloads = [getattr(response, "structuredContent", None)]
    for item in response.content:
        if item.type == "text":
            try:
                payloads.append(load_record(item.text))
            except json.JSONDecodeError:
                # MCP permits ordinary prose alongside structured results.
                continue
            except ValueError:
                return True
    return payloads_failed(payloads)


def payloads_failed(payloads):
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        if payload.get("success") is False or payload.get("converged") is False:
            return True
        if str(payload.get("status")).lower() in {
            "error",
            "failed",
            "failure",
            "blocked",
            "approval_required",
            "invalid",
        }:
            return True
        provenance = payload.get("provenance")
        if isinstance(provenance, dict) and provenance.get("converged") is False:
            return True
        gate = payload.get("qualityGate")
        if isinstance(gate, dict) and str(gate.get("verdict")).lower() in {
            "failed",
            "blocked",
            "fail",
        }:
            return True
    return False


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
