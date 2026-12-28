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
    JAVA_OPTIONS,
    check_flash_fields,
    launch_profile,
    read_arguments,
    response_context,
    validate_arguments,
)

NO_REMOTE = (
    "No remote retry. Nothing was sent to a remote service. "
    "Run mcp_stdio.py --doctor to see what this host is missing."
)


MCP_REQUIRED = (
    "This session requires local MCP. No calculation was run. "
    "Restore the approved runner before starting a new attempt."
)


def lab_allowed():
    """Only the public desktop lab can substitute JPype for an absent runner."""
    # JPype cannot apply the server's deployment policy.
    try:
        profile = launch_profile()
    except ValueError:
        return False
    if profile not in ("", "DESKTOP_ENGINEER"):
        return False
    if os.getenv("QUARKUS_PROFILE", "").strip().lower() not in ("", "stdio"):
        return False
    if os.getenv("NEQSIM_REQUIRE_MCP", "0") != "0" or any(
        os.getenv(key)
        for key in ("NEQSIM_MCP_JAR", "NEQSIM_MCP_API_KEY", "NEQSIM_MCP_ADMIN_TOKEN")
    ):
        return False

    # An explicit JVM profile, including a desktop override, requires MCP.
    for key in JAVA_OPTIONS:
        options = os.getenv(key, "").replace('"', "").replace("'", "")
        if "-Dneqsim.mcp.profile" in options or "-Dquarkus.profile" in options:
            return False
    return True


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
        cause = str(exc) or type(exc).__name__
    if name == "runFlash" and allow_lab:
        if not lab_allowed():
            raise RuntimeError(f"{reason}. {MCP_REQUIRED} {NO_REMOTE}")
        try:
            return direct_lab(arguments, reason)
        except ImportError as exc:
            # The fallback needs the wheel. Report both missing routes together.
            raise RuntimeError(
                f"{reason}: {cause}. The direct Python route is also unavailable: "
                f"{exc}. No calculation was run. {NO_REMOTE}"
            ) from exc
        except ValueError as exc:
            # Lead with the cause. The fallback's own reason follows. It may be
            # an input outside the public exercise or a failed result check.
            raise ValueError(
                f"{reason}: {cause}. The Python fallback gave no result: {exc}. "
                f"{NO_REMOTE}"
            ) from exc
    raise RuntimeError(f"{reason}: {cause}. No calculation was run. {NO_REMOTE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool")
    parser.add_argument("--mode", choices=("stable", "development"))
    parser.add_argument("--require-mcp", action="store_true")
    parser.add_argument(
        "--input",
        type=Path,
        help="read the JSON arguments from this UTF-8 file, not stdin "
        "(for shells without input redirection, such as PowerShell)",
    )
    args = parser.parse_args()
    try:
        arguments = read_arguments(args.tool, source=args.input)
        if args.mode:
            from runner_modes import activate
            identity = activate(args.mode)
        result = asyncio.run(
            execute(args.tool, arguments, allow_lab=not (args.require_mcp or args.mode))
        )
        if args.mode:
            result["runner"] = identity
    except ValueError as exc:
        parser.error(str(exc))
    except (RuntimeError, ImportError, OSError) as exc:
        # One readable line for the host. A traceback helps nobody here.
        print(
            json.dumps(
                {"status": "error", "stage": "local_start_or_call", "message": str(exc)}
            ),
            file=sys.stderr,
        )
        sys.exit(1)
    print(json.dumps(result, allow_nan=False))
    sys.exit(int(result.get("failed", False)))
