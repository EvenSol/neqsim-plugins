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

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _runtime_release import RELEASE, SHA256
from _runtime_release import WHEEL_RELEASE as WHEEL_RELEASE

JAR_NAME = f"neqsim-mcp-server-{RELEASE}-runner.jar"
JAR_URL = f"https://github.com/equinor/neqsim/releases/download/v{RELEASE}/{JAR_NAME}"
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


def file_sha256(path):
    with path.open("rb") as file:
        digest = hashlib.sha256()
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()


def verified(path):
    return file_sha256(path) == SHA256


class OfflineRunnerMissing(FileNotFoundError):
    """No cached release in offline mode. No server or tool has started."""


# NeqSim 3.32.0 IndustrialProfile.initialDeploymentMode defaults to desktop
# on an unknown name. Never let a misspelled or ignored restriction do that.
PROFILES = {"DESKTOP_ENGINEER", "STUDY_TEAM", "DIGITAL_TWIN", "ENTERPRISE"}
JAVA_OPTIONS = (
    "JAVA_TOOL_OPTIONS",
    "JDK_JAVA_OPTIONS",
    "_JAVA_OPTIONS",
    "NEQSIM_MCP_JAVA_OPTS",
)


def launch_profile():
    """Check the deployment settings shared by both local MCP clients."""
    profile = os.getenv("NEQSIM_MCP_PROFILE", "").strip().upper()
    error = "Invalid or conflicting local MCP profile. Set NEQSIM_MCP_PROFILE."
    if profile and profile not in PROFILES:
        raise ValueError(error)

    for key in JAVA_OPTIONS:
        options = os.getenv(key, "")
        # The JVM can echo its options to stderr before MCP initializes.
        # Recognize quoted property names too. Never log the offending text.
        plain = options.replace('"', "").replace("'", "")
        if "-Dneqsim.mcp.adminToken" in plain or "-Dneqsim.mcp.apiKey" in plain:
            raise ValueError(
                "Unsafe local MCP credential option. Use the deployment's "
                "secret environment settings instead of Java properties."
            )
        flag = "-Dneqsim.mcp.profile"
        if flag not in plain:
            continue
        # Only these two channels reach the session JVM. The full pack's
        # launcher interprets NEQSIM_MCP_JAVA_OPTS, but java -jar does not.
        # Require one unambiguous assignment per channel.
        if key not in ("JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS"):
            raise ValueError(error)
        matches = [v for v in options.split() if v.startswith(flag + "=")]
        if plain.count(flag) != 1 or len(matches) != 1:
            raise ValueError(error)
        mode = matches[0].split("=", 1)[1]
        if mode not in PROFILES or (profile and profile != mode):
            raise ValueError(error)
        profile = mode
    return profile


def resolve_jar(*, allow_download=True):
    """Resolve the configured override or verified release, optionally from cache only."""
    launch_profile()
    override = os.environ.get("NEQSIM_MCP_JAR")
    if override:
        jar = Path(override).expanduser().resolve(strict=True)
        if not jar.is_file():
            raise ValueError(f"Expected a JAR file: {jar}")
        return jar
    cache = Path(
        os.environ.get("NEQSIM_MCP_CACHE", Path.home() / ".cache/neqsim-session")
    )
    target = cache / JAR_NAME
    if target.exists() and verified(target):
        return target.resolve()
    if os.environ.get("NEQSIM_OFFLINE") == "1":
        if target.exists() or target.is_symlink():
            raise ValueError("Offline runner checksum mismatch")
        raise OfflineRunnerMissing(
            "Offline mode requires a cached verified runner or NEQSIM_MCP_JAR"
        )
    if not allow_download:
        if target.exists() or target.is_symlink():
            raise ValueError("Cached runner checksum mismatch")
        raise OfflineRunnerMissing("No verified MCP runner in the cache")
    cache.mkdir(parents=True, exist_ok=True)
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
    profile = launch_profile()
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
    if profile:
        env["NEQSIM_MCP_PROFILE"] = profile
    env.setdefault("JAVA_TOOL_OPTIONS", "-Xms32m -Xmx384m -XX:ActiveProcessorCount=2")
    return env


def stdio_launch(jar):
    """Shared Java arguments and child environment for both session clients."""
    env = java_environment()
    # HotSpot can print warnings (e.g. perfdata lock contention) before
    # Quarkus can redirect logs. Reserve stdout for MCP. Put the stderr
    # default first so an operator's explicit stderr/file settings still win.
    env["JAVA_TOOL_OPTIONS"] = "-Xlog:all=warning:stderr " + env["JAVA_TOOL_OPTIONS"]
    project_args = []
    project_directory = env.get("NEQSIM_MCP_PROJECT_DIRECTORY", "").strip()
    if project_directory:
        project_path = Path(project_directory).expanduser()
        if not project_path.is_absolute():
            raise ValueError("NEQSIM_MCP_PROJECT_DIRECTORY must be an absolute path")
        project_args.append(f"-Dneqsim.mcp.projectDirectory={project_path}")
    args = [
        "-Xlog:all=off:stdout",
        "-Dfile.encoding=UTF-8",
        "-Dstdout.encoding=UTF-8",
        "-Dquarkus.profile=stdio",
        "-Dquarkus.banner.enabled=false",
        *project_args,
        # Match NeqsimMcpLauncher. Port zero alone opens an ephemeral listener.
        "-Dquarkus.http.host-enabled=false",
        "-jar",
        str(jar),
    ]
    return args, env


PROFILE_TOOL = "manageIndustrialProfile"
PROFILE_QUERY = {"profileJson": {"action": "getActive"}}
PROFILE_ERROR = "Cannot verify local MCP profile. No case was submitted."


def require_active_profile(response, expected):
    """Require the pinned getActive contract from this JVM before sending a case."""
    if response.get("isError", False) is not False:
        raise RuntimeError(PROFILE_ERROR)
    records = []
    if "structuredContent" in response:
        records.append(response["structuredContent"])
    for block in response.get("content", []):
        if block.get("type") != "text":
            raise RuntimeError(PROFILE_ERROR)
        records.append(load_record(block["text"]))

    # The 3.32.0 server repeats the mode in its normalized data. A partial
    # or contradictory reply cannot establish the deployment setting.
    if not records or any(record != records[0] for record in records[1:]):
        raise RuntimeError(PROFILE_ERROR)
    record = records[0]
    if (
        not isinstance(record, dict)
        or record.get("tool") != PROFILE_TOOL
        or record.get("status") != "success"
        or record.get("activeMode") != expected
        or not isinstance(record.get("data"), dict)
        or record["data"].get("activeMode") != expected
        or not isinstance(record.get("validation"), dict)
        or record["validation"].get("valid") is not True
        or not isinstance(record.get("qualityGate"), dict)
        or record["qualityGate"].get("verdict") != "passed"
        or payloads_failed(records)
    ):
        raise RuntimeError(PROFILE_ERROR)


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

    if not shutil.which("java"):
        raise FileNotFoundError("Java 21+ not found on PATH")
    args, env = stdio_launch(resolve_jar())
    server = StdioServerParameters(env=env, command="java", args=args)
    expected = env.get("NEQSIM_MCP_PROFILE")
    try:
        async with (
            stdio_client(server) as streams,
            ClientSession(*streams, read_timeout_seconds=timedelta(minutes=2)) as session,
        ):
            await session.initialize()
            if expected:
                reply = await session.call_tool(PROFILE_TOOL, PROFILE_QUERY)
                require_active_profile(
                    reply.model_dump(mode="json", by_alias=True, exclude_none=True),
                    expected,
                )
                expected = None
            yield session
    except Exception:
        # Task group failures can include server diagnostics. Report only the
        # failed check, and preserve ordinary errors once the session is usable.
        if expected:
            raise RuntimeError(PROFILE_ERROR) from None
        raise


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
    try:
        return await run_command()
    except (ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


async def run_command():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true")
    action.add_argument("--describe", metavar="TOOL")
    action.add_argument("--call", metavar="TOOL", help="read JSON arguments from stdin")
    parser.add_argument(
        "--input", type=Path, help="read the JSON arguments from this file, not stdin"
    )
    args = parser.parse_args()
    if args.call:
        try:
            arguments = read_arguments(args.call, source=args.input)
        except (ValueError, OSError) as exc:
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
        return int(response_failed(response, **response_context(name, arguments)))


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


def _validate_feed(feed):
    """A batch override replaces the whole feed, not individual fractions."""
    if not isinstance(feed, dict):
        raise ValueError("Expected a JSON object for flash components")  # noqa: TRY004
    # NeqSimTools advertises mole fractions for flashes and envelopes.
    # FlashRunner and PhaseEnvelopeRunner take component amounts,
    # so a partial feed can otherwise be silently
    # rescaled. Match the total tolerance of the pinned community
    # neqsim-fluid-quality-check (FluidQualityChecker.__init__). Leave
    # species resolution and the engineering assessment to their owners.
    if not feed or any(not isinstance(k, str) or not k.strip() for k in feed):
        raise ValueError("Expected named flash components")
    if any(type(x) not in (int, float) or not 0 <= x <= 1 for x in feed.values()):
        raise ValueError("Expected numeric mole fractions from 0 to 1")
    if abs(math.fsum(feed.values()) - 1.0) > 1e-6:
        raise ValueError(
            "Mole fractions must sum to 1 within 1e-6. Check the feed basis."
        )


def _decode(value):
    return load_record(value) if isinstance(value, str) else value


def _validate_batch_case(case, default_flash):
    # NeqSim 3.32.0 NeqSimTools.runBatch passes cases through unchanged.
    # BatchRunner.mergeJsonObjects overlays each object on the base flash.
    # Only FlashRunner.run fields are consumed here. In particular a sibling
    # temperatureUnit is ignored and a bare temperature is read as kelvin.
    if not isinstance(case, dict):
        raise ValueError("Expected a runBatch case object")  # noqa: TRY004
    quantities = {"temperature", "pressure", "enthalpy", "entropy", "volume"}
    extra = (
        case.keys() - quantities - {"model", "mixingRule", "components", "flashType"}
    )
    if extra:
        raise ValueError(
            "Unsupported runBatch case fields: "
            + ", ".join(sorted(extra))
            + ". Use model inside a case and put units beside value in each quantity."
        )
    if "components" in case:
        _validate_feed(case["components"])
    for key in ("model", "flashType"):
        if key in case and (not isinstance(case[key], str) or not case[key].strip()):
            raise ValueError(f"Expected text for {key}")
    if "mixingRule" in case:
        rule = case["mixingRule"]
        if type(rule) not in (str, int) or not str(rule).strip():
            raise ValueError("Expected a mixing rule name or integer")
    flash = case.get("flashType", default_flash)
    spec = {"PH": "enthalpy", "PS": "entropy", "TV": "volume"}.get(flash)
    if spec and spec not in case:
        raise ValueError(f"{flash} requires {spec}")
    for key in quantities.intersection(case):
        if key not in ("temperature", "pressure", spec):
            raise ValueError(f"{flash} does not use {key}")
        value = case[key]
        if isinstance(value, dict):
            if (
                set(value) != {"value", "unit"}
                or not isinstance(value["unit"], str)
                or not value["unit"].strip()
            ):
                raise ValueError(f"Expected value and unit for {key}")
            value = value["value"]
        if type(value) not in (int, float) or (
            isinstance(value, float) and not math.isfinite(value)
        ):
            raise ValueError(f"Expected a finite number for {key}")


def _number(value):
    return type(value) in (int, float) and -math.inf < value < math.inf


# Wire identities from FlowAssuranceRunner.createFluid and the ECPA adapter,
# FluidDefaults.resolveMixingRule and EosMixingRuleType. These are checks
# on the returned metadata only. Never change the user's dispatch.
_HYDRATE_MODELS = {
    "SRK": ("SRK-EOS", "CLASSIC"),
    "PR": ("PR-EOS", "CLASSIC"),
    "CPA": ("CPAs-SRK-EOS-statoil", "CLASSIC_TX_CPA"),
    "ECPA": ("Electrolyte-CPA-EOS-statoil", "CLASSIC_TX_CPA"),
    "GERG2008": ("GERG2008-EOS", "CLASSIC"),
    "PCSAFT": ("PCSAFT-EOS", "CLASSIC"),
    "UMRPRU": ("UMR-PRU-MC-EoS", "HV"),
}
_RULE_IDS = {
    "NO": 1,
    "CLASSIC": 2,
    "CLASSIC_HV": 3,
    "HV": 4,
    "WS": 5,
    "CPA_MIX": 7,
    "CLASSIC_T": 8,
    "CLASSIC_T_CPA": 9,
    "CLASSIC_TX_CPA": 10,
    "SOREIDE_WHITSON": 11,
    "CLASSIC_T2": 12,
}


def _hydrate_request(spec):
    """Guard the nested FlowAssuranceRunner.runHydrateRiskMap binding.

    The advertised outer schema cannot describe which settings the chosen
    analysis reads. Revisit this list when updating the runner pin. The
    runner rejects unsupported models, fields and analysisConfig itself.
    ECPA requires a server supporting the electrolyte map; older servers may
    reject it, and the client must not fall back to CPA.
    """
    # Do not rewrite aliases (including CPA-SRK) or accept an ignored inhibitor.
    model = spec.get("model", "SRK")
    if not isinstance(model, str) or model.upper() not in _HYDRATE_MODELS:
        raise ValueError("Unsupported hydrateRiskMap model")
    if "analysisConfig" in spec and spec["analysisConfig"] != {}:
        raise ValueError(
            "hydrateRiskMap does not apply analysisConfig in 3.32.0. "
            "Supply a confirmed molar feed including any inhibitor in components."
        )
    unknown = spec.keys() - {
        "analysis",
        "analysisConfig",
        "model",
        "mixingRule",
        "components",
        "pressure_bara",
        "temperature_C",
        "profilePoints",
    }
    if unknown:
        raise ValueError(
            "Unsupported hydrateRiskMap fields: " + ", ".join(sorted(unknown))
        )
    feed = spec.get("components")
    # This API uses addComponent(name, amount). Preserve the submitted
    # molar basis, including deliberate zero and trace amounts.
    if (
        not isinstance(feed, dict)
        or not feed
        or any(
            not key.strip() or not _number(amount) or amount < 0
            for key, amount in feed.items()
        )
        or not any(feed.values())
    ):
        raise ValueError("Expected named nonnegative molar amounts in components")
    if model.upper() == "ECPA":
        rule = spec.get("mixingRule", "CLASSIC_TX_CPA")
        if not isinstance(rule, str) or rule.strip().upper() not in (
            "10", "CLASSIC_TX_CPA"
        ):
            raise ValueError("ECPA requires mixing rule 10 (CLASSIC_TX_CPA)")
        if any(
            amount > 0 and key.casefold() in {"nacl", "kcl", "cacl2"}
            for key, amount in feed.items()
        ):
            raise ValueError(
                "ECPA requires explicit charge-balanced ions, not molecular salt"
            )
        # The native nonreactive adapter omits zero amounts. Do not allow
        # a request that the existing exact-feed receipt cannot reconcile.
        if any(amount == 0 for amount in feed.values()):
            raise ValueError(
                "ECPA components must be positive; omit zero amounts explicitly"
            )
    for index, point in enumerate(_hydrate_points(spec)):
        if (
            not isinstance(point, dict)
            or set(point) != {"km", "pressure_bara", "temperature_C"}
            or not all(_number(value) for value in point.values())
            or point["pressure_bara"] <= 0
            or point["temperature_C"] <= -273.15
        ):
            raise ValueError(
                f"Invalid hydrate point {index}. Use km, positive pressure_bara and temperature_C above absolute zero."
            )


def _hydrate_points(spec):
    """Use the 3.32.0 mapper's distance of zero for a single point."""
    if "profilePoints" in spec:
        if "pressure_bara" in spec or "temperature_C" in spec:
            raise ValueError(
                "Use either profilePoints or one operating point, not both"
            )
        points = spec["profilePoints"]
        if not isinstance(points, list) or not points:
            raise ValueError("Expected nonempty profilePoints")
    else:
        points = [
            {
                "km": 0,
                "pressure_bara": spec.get("pressure_bara"),
                "temperature_C": spec.get("temperature_C"),
            }
        ]
    return points


def validate_arguments(name, arguments):
    """Check both MCP encodings without changing the submitted values."""
    if not isinstance(arguments, dict):
        raise ValueError("Expected JSON object arguments")  # noqa: TRY004
    if name == "runFlowAssurance":
        spec = _decode(arguments.get("flowAssuranceJson"))
        if not isinstance(spec, dict):
            raise ValueError("Expected flowAssuranceJson object")
        if spec.get("analysis") == "hydrateRiskMap":
            _hydrate_request(spec)
    if (
        name in ("runFlash", "runBatch", "getPhaseEnvelope")
        and "components" in arguments
    ):
        _validate_feed(_decode(arguments["components"]))
    if name == "runBatch":
        cases = _decode(arguments.get("cases"))
        if not isinstance(cases, list) or not 1 <= len(cases) <= 500:
            raise ValueError("runBatch requires 1 to 500 cases")
        flash = arguments.get("flashType")
        if not isinstance(flash, str) or not flash.strip():
            raise ValueError("Expected a runBatch flashType")
        for index, case in enumerate(cases):
            try:
                _validate_batch_case(case, flash)
            except ValueError as exc:
                raise ValueError(f"Invalid runBatch cases[{index}]: {exc}") from exc


def check_flash_fields(name, arguments, tool):
    """Check the discovered tool signature before sending any tool calls.

    The 3.32.0 runFlash and getPhaseEnvelope tools do not advertise mixingRule.
    Use the actual discovery result so a newer runner can advertise more
    options. Do not strip a field or silently substitute the server default.
    """
    if name not in ("runFlash", "runBatch", "getPhaseEnvelope", "runFlowAssurance"):
        return
    schema = tool.get("inputSchema") if isinstance(tool, dict) else tool.inputSchema
    properties = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(properties, dict) or not properties:
        raise ValueError(f"Cannot check {name} fields without an input schema")
    unknown = arguments.keys() - properties.keys()
    if unknown:
        raise ValueError(
            f"Fields not advertised by {name}: " + ", ".join(sorted(unknown))
        )
    missing = set(schema.get("required", ())) - arguments.keys()
    if missing:
        raise ValueError(
            f"Missing required {name} fields: " + ", ".join(sorted(missing))
        )
    for key, value in arguments.items():
        kind = properties[key].get("type")
        if kind == "number" and (
            type(value) not in (int, float)
            or (isinstance(value, float) and not math.isfinite(value))
        ):
            raise ValueError(f"Expected a finite number for {name} field {key}")
        if kind == "string" and (not isinstance(value, str) or not value.strip()):
            raise ValueError(f"Expected text for {name} field {key}")


def read_arguments(name, *, batch=False, source=None):
    """Check all arguments before starting a server or dispatching case one.

    The JSON comes from stdin, or from a UTF-8 file named with --input. A
    file also works in shells without input redirection, such as PowerShell.
    """
    if source is not None:
        text = Path(source).read_text(encoding="utf-8-sig")
    elif sys.stdin.isatty():
        text = ""
    else:
        text = sys.stdin.read().lstrip("\ufeff")
    if not text.strip():
        raise ValueError(
            "No tool arguments received. Send them as JSON on stdin or with --input FILE."
        )
    data = load_record(text)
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


def response_context(name, arguments):
    """Bind response checks to the validated request, not the returned tool label."""
    if name == "runBatch":
        return {"batch": arguments}
    if name == "runFlowAssurance":
        spec = _decode(arguments["flowAssuranceJson"])
        if spec.get("analysis") == "hydrateRiskMap":
            return {"hydrate": spec}
    return {}


def response_failed(response, *, batch=None, hydrate=None):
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
    return payloads_failed(payloads, batch=batch, hydrate=hydrate)


def _batch_failed(payload, batch):
    """Reconcile the pinned BatchRunner summary and zero-based rows.

    A warning (for example PR with water) still belongs to its row. Never
    turn a missing row or a different model into a successful sensitivity.
    """
    cases = _decode(batch["cases"])
    # The server can report solver success while trimming rows or fluid
    # details to stay below the MCP transport limit.
    if payload.get("truncation", {}).get("truncated"):
        return True
    data = payload.get("data", payload)
    if not isinstance(data, dict) or payload.get("status") != "success":
        return True
    # Alpha.2 avoids duplicating large batch rows in data, retaining them
    # at the top level. An explicitly present conflicting copy is still
    # invalid, as are missing rows in both locations.
    summary = data.get("summary", payload.get("summary"))
    rows = data.get("results", payload.get("results"))
    if not isinstance(summary, dict) or not isinstance(rows, list):
        return True
    # ApiEnvelope also exposes compatibility copies at the top level.
    if (
        payload.get("summary", summary) != summary
        or payload.get("results", rows) != rows
    ):
        return True
    if len(rows) != len(cases) or summary.get("failedCaseIndices"):
        return True
    counts = {"totalCases": len(cases), "succeeded": len(cases), "failed": 0}
    if any(
        type(summary.get(k)) is not int or summary[k] != v for k, v in counts.items()
    ):
        return True
    for index, (row, case) in enumerate(zip(rows, cases)):
        if (
            not isinstance(row, dict)
            or type(row.get("caseIndex")) is not int
            or row["caseIndex"] != index
        ):
            return True
        if row.get("truncation", {}).get("truncated"):
            return True
        if row.get("status") != "success" or payloads_failed([row]):
            return True
        detail = row.get("data", row)
        flash = detail.get("flash") if isinstance(detail, dict) else None
        if not isinstance(flash, dict) or row.get("flash", flash) != flash:
            return True
        # FlashRunner writes the fluid into data and also provides a
        # compatibility copy. A successful summary or flash header alone
        # cannot stand in for the state consumed by downstream clients.
        fluid = detail.get("fluid")
        if not isinstance(fluid, dict) or row.get("fluid", fluid) != fluid:
            return True
        for field in ("composition", "conditions", "properties"):
            section = fluid.get(field)
            if not isinstance(section, dict) or not section:
                return True
        model = case.get("model", batch["eos"]).upper()
        provenance = row.get("provenance")
        gate = row.get("qualityGate")
        if not isinstance(gate, dict) or gate.get("verdict") not in (
            "passed",
            "warning",
        ):
            return True
        if not isinstance(provenance, dict) or provenance.get("converged") is not True:
            return True
        if flash.get("model") != model or provenance.get("model") != model:
            return True
        if (
            "mixingRule" in case
            and provenance.get("mixingRule") != str(case["mixingRule"]).strip()
        ):
            return True
        # FlashRunner.normalizeFlashType shortens the long dew/bubble names.
        kind = case.get("flashType", batch["flashType"])
        if flash.get("flashType") != kind.replace("PointTemperature", "PointT").replace(
            "PointPressure", "PointP"
        ):
            return True
    return False


def _incomplete_envelope(payload):
    """Check the response contract, without deciding whether a curve is physical.

    PhaseEnvelopeRunner in 3.32.0 can return success and a warning for
    zero points. Never present that or a trimmed curve as a completed run.
    """
    data = payload.get("data")
    if not isinstance(data, dict) or payload.get("status") != "success":
        return True
    points = data.get("envelope")
    count = data.get("numberOfPoints")
    if (
        not isinstance(points, list)
        or not points
        or type(count) is not int
        or count != len(points)
    ):
        return True
    truncation = payload.get("truncation", {})
    if not isinstance(truncation, dict) or truncation.get("truncated"):
        return True
    for point in points:
        if not isinstance(point, dict) or point.get("branch") not in ("dew", "bubble"):
            return True
        for key in ("pressure_bara", "temperature_K", "temperature_C"):
            value = point.get(key)
            if type(value) not in (int, float) or not -math.inf < value < math.inf:
                return True
    for key in ("model", "numberOfPoints", "envelope", "criticalPoints"):
        if key in payload and payload[key] != data.get(key):
            return True
    return False


def _incomplete_hydrate_map(payload):
    # FlowAssuranceRunner 3.32.0 flags an entirely unknown profile, but a
    # partially unknown profile may still carry a passing quality gate.
    data = payload.get("data")
    if payload.get("status") != "success" or not isinstance(data, dict):
        return True
    rows = data.get("profile")
    count = data.get("totalPoints")
    truncation = payload.get("truncation", {})
    if (
        not isinstance(rows, list)
        or not rows
        or type(count) is not int
        or count != len(rows)
        or type(data.get("unknownPointCount")) is not int
        or data["unknownPointCount"] != 0
        or not isinstance(truncation, dict)
        or truncation.get("truncated")
    ):
        return True
    keys = (
        "distance_km",
        "pressure_bara",
        "actualTemperature_C",
        "hydrateTemperature_C",
        "subcooling_C",
    )
    return any(
        not isinstance(row, dict)
        or row.get("riskLevel") not in ("LOW", "MEDIUM", "HIGH", "CRITICAL")
        or not all(_number(row.get(key)) for key in keys)
        for row in rows
    )


def _hydrate_basis_matches(data, provenance, spec):
    """Bind the resolved fluid to the same request as the stations."""
    model, default = _HYDRATE_MODELS[spec.get("model", "SRK").upper()]
    rule = spec.get("mixingRule")
    if rule is not None and not isinstance(rule, str):
        return False
    name = (rule or "").strip().upper() or default
    if spec.get("model", "SRK").upper() == "ECPA":
        if name == "10":
            name = "CLASSIC_TX_CPA"
        if name != "CLASSIC_TX_CPA":
            return False
    number = _RULE_IDS.get(name)
    if (
        number is None
        or data.get("model") != model
        or provenance.get("model") != model
        or provenance.get("thermodynamicModel") != model
        or data.get("mixingRuleName") != name
        or type(data.get("mixingRule")) is not int
        or data["mixingRule"] != number
        or provenance.get("mixingRule") != str(number)
    ):
        return False

    feed = data.get("feed")
    if not isinstance(feed, dict) or feed.get("basis") != "mole_fraction":
        return False
    fractions = feed.get("components")
    amounts = spec["components"]
    if not isinstance(fractions, dict) or len(fractions) != len(amounts):
        return False
    # ComponentInterface.getComponentNameFromAlias returns canonical names.
    # Recognize common verified spellings only. Never pair by array order
    # or silently merge two names that resolve to the same component.
    aliases = {
        "c1": "methane",
        "c2": "ethane",
        "c3": "propane",
        "n2": "nitrogen",
        "h2o": "water",
        "ethylene glycol": "MEG",
        "monoethylene glycol": "MEG",
        "carbon dioxide": "CO2",
        "nc4": "n-butane",
        "ic4": "i-butane",
    }
    actual = {key.casefold(): value for key, value in fractions.items()}
    if len(actual) != len(amounts):
        return False
    total = sum(float(value) for value in amounts.values())
    if not math.isfinite(total) or total <= 0:
        return False
    for component, amount in amounts.items():
        key = component.casefold()
        value = actual.pop(aliases.get(key, key).casefold(), None)
        # The runner divides moles by total moles. Allow relative summation
        # roundoff only, so even a trace inhibitor cannot become zero.
        if (
            not _number(value)
            or not 0 <= value <= 1
            or (amount > 0 and value == 0)
            or not math.isclose(value, amount / total, rel_tol=1e-12, abs_tol=0)
        ):
            return False
    return True


def direct_solve_failed(payload):
    """Cases 01 and 03 require a direct NeqSim solve on the pinned 3.32.0 runner."""
    origin = payload.get("provenance")
    if not isinstance(origin, dict):
        return True
    # The runner reports convergence twice. A passing outer status must
    # never override missing or contradictory solver evidence.
    detail = origin.get("convergence")
    if (
        origin.get("engine") != "NeqSim"
        or origin.get("resultOrigin") != "direct_computation"
        or origin.get("converged") is not True
        or not isinstance(detail, dict)
        or detail.get("converged") is not True
    ):
        return True
    # The MCP server may add pipeline validation after the runner reports
    # success. Do not let a passing outer gate conceal an explicit failure.
    for field, flag in (("validation", "valid"), ("autoValidation", "passed")):
        if field in payload:
            check = payload[field]
            if (
                not isinstance(check, dict)
                or check.get(flag) is not True
                or check.get("errors", 0)
            ):
                return True
    return False


def _hydrate_mismatch(payload, spec):
    """Reconcile the returned stations and summary with the original request.

    HydrateRiskMapper echoes each station in insertion order. Its 3.32.0
    subcooling_C is actual minus equilibrium. Cross-check those reported
    fields only. Leave the equilibrium and risk thresholds to NeqSim.
    """
    gate = payload.get("qualityGate")
    provenance = payload.get("provenance")
    if (
        payload.get("tool") != "runFlowAssurance"
        or payload.get("analysis") != "hydrateRiskMap"
        or direct_solve_failed(payload)
        or not isinstance(gate, dict)
        or gate.get("verdict") not in ("passed", "warning")
        or gate.get("engineeringReviewRequired") is not True
        or _incomplete_hydrate_map(payload)
    ):
        return True
    data = payload["data"]
    # The currently pinned runner predates saline applicability warnings.
    # A recognized salt in a non-electrolyte result must never look passed.
    # Preserve the response for review, without silently changing the model.
    if spec.get("model", "SRK").upper() != "ECPA":
        salts = [
            key
            for key, amount in spec["components"].items()
            if amount > 0
            and (
                key.casefold() in {"nacl", "kcl", "cacl2"}
                or key.endswith(("+", "-"))
            )
        ]
        if salts:
            warnings = payload.get("warnings")
            if (
                gate.get("verdict") != "warning"
                or not isinstance(warnings, list)
                or not all(isinstance(w, str) for w in warnings)
            ):
                return True
            text = " ".join(warnings).casefold()
            if "ecpa" not in text or any(salt.casefold() not in text for salt in salts):
                return True
    if not _hydrate_basis_matches(data, provenance, spec):
        return True
    requested = _hydrate_points(spec)
    rows = data["profile"]
    if len(rows) != len(requested):
        return True
    for point, row in zip(requested, rows):
        # Coordinates are echoed, not calculated. Never match by pressure
        # alone: several stations may have the same pressure.
        if (
            row["distance_km"] != point["km"]
            or row["pressure_bara"] != point["pressure_bara"]
            or row["actualTemperature_C"] != point["temperature_C"]
        ):
            return True
        margin = row["actualTemperature_C"] - row["hydrateTemperature_C"]
        # Same 1e-7 K roundoff allowance as benchmarks/flow.py.
        if not math.isclose(margin, row["subcooling_C"], rel_tol=0, abs_tol=1e-7):
            return True
    minimum = data.get("minimumSubcooling_C")
    levels = [row["riskLevel"] for row in rows]
    severity = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
    return (
        not _number(minimum)
        or not math.isclose(
            minimum, min(row["subcooling_C"] for row in rows), rel_tol=0, abs_tol=1e-7
        )
        or type(data.get("criticalPointCount")) is not int
        or data["criticalPointCount"] != levels.count("CRITICAL")
        or data.get("overallRisk") != max(levels, key=severity.index)
    )


def payloads_failed(payloads, *, batch=None, hydrate=None):
    if batch is not None or hydrate is not None:
        records = [p for p in payloads if isinstance(p, dict)]
        if not records:
            return True
        if batch is not None and any(_batch_failed(p, batch) for p in records):
            return True
        if hydrate is not None and any(_hydrate_mismatch(p, hydrate) for p in records):
            return True
        # An SDK may expose both the JSON text and structured results.
        # Never select whichever copy happens to look more favorable.
        if any(p != records[0] for p in records[1:]):
            return True
    for payload in payloads:
        if not isinstance(payload, dict):
            continue
        if (
            hydrate is None
            and payload.get("tool") == "runFlowAssurance"
            and payload.get("analysis") == "hydrateRiskMap"
            and _incomplete_hydrate_map(payload)
        ):
            return True
        if payload.get("tool") == "getPhaseEnvelope" and _incomplete_envelope(payload):
            return True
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

