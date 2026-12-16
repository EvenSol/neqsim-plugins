"""Prefer in-session Java MCP and never forward inputs to a hosted service."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys

# Hosts that set PYTHONSAFEPATH=1 (or run python -P) omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcp_session import (
    check_flash_fields,
    read_arguments,
    response_context,
    validate_arguments,
)


def lab_allowed():
    return (
        not os.getenv("NEQSIM_MCP_JAR") and os.getenv("NEQSIM_REQUIRE_MCP", "0") == "0"
    )


def direct_lab(arguments, reason):
    from flash import lab_temperature, methane_water_flash
    from water_lab import check

    result = methane_water_flash(lab_temperature(arguments))
    return {
        "route": "local-jpype",
        "fallback_reason": reason,
        "result": result,
        "checks": check(result),
    }


async def execute(name, arguments, *, allow_lab=True):
    validate_arguments(name, arguments)
    context = response_context(name, arguments)
    startup = True
    try:
        from mcp_session import (
            available_tools,
            open_session,
            response_failed,
            sdk_supported,
        )

        # A missing SDK or an untested major version uses the bundled client.
        if not sdk_supported():
            from mcp_stdio import call, engineering_failed

            def mark_started():
                nonlocal startup
                startup = False

            # Discovery and cleanup failures cannot authorize a second route.
            response = await asyncio.to_thread(
                call, name, arguments, on_started=mark_started
            )
            return {
                "route": "local-stdio",
                "failed": engineering_failed(response, **context),
                "response": response,
            }

        async with open_session() as session:
            startup = False
            tools = await available_tools(session)
            # Raise validation errors outside the SDK task groups so a
            # single actionable error reaches the caller.
            if name not in tools:
                rejection = RuntimeError(
                    "Tool unavailable or restricted. Check the session policy."
                )
            else:
                try:
                    check_flash_fields(name, arguments, tools[name])
                except ValueError as exc:
                    rejection = exc
                else:
                    response = await session.call_tool(name, arguments)
                    return {
                        "route": "local-stdio",
                        "failed": response_failed(response, **context),
                        "response": response.model_dump(
                            mode="json", by_alias=True, exclude_none=True
                        ),
                    }
        raise rejection
    except (ImportError, FileNotFoundError, TimeoutError, ConnectionError) as exc:
        if not startup:
            raise
        reason = "local startup failed (" + type(exc).__name__ + ")"
    if name == "runFlash" and allow_lab and lab_allowed():
        return direct_lab(arguments, reason)
    raise RuntimeError(
        reason
        + ". No remote retry. Check local requirements or use an approved local API."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool")
    parser.add_argument("--require-mcp", action="store_true")
    args = parser.parse_args()
    try:
        arguments = read_arguments(args.tool)
        result = asyncio.run(
            execute(args.tool, arguments, allow_lab=not args.require_mcp)
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, allow_nan=False))
    sys.exit(int(result.get("failed", False)))
