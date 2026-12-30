"""Resolve public workflows and execute the local reservoir-to-export reference case."""

import argparse
import asyncio
from importlib.metadata import PackageNotFoundError, version
import json
import math
from pathlib import Path
import re
import sys

# Hosts that set PYTHONSAFEPATH=1 (or run python -P) omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from workflow_registry import AGENTS, CORE, SKILLS, Registry

REFS = Path(__file__).resolve().parents[1] / "references"
CARBON = r"(?:CO[2₂]|carbon dioxide|CCS)"
TRANSPORT = r"(?:transport(?:ation)?|pipelines?)"
ROLES = {
    "pvt-agent": (r"\b(pvt|flash|fluid|composition|phase)\b", (), "checked fluid"),
    # A core agent. Dry gas seal systems only: labyrinth seals have their own workflow.
    "rotating-equipment": (
        r"\b(?:dry[- ]gas[- ]seals?|seal[- ]gas|compressor (?:shaft )?seals?|"
        r"(?:primary|secondary)[- ]seal vent)\b",
        (),
        "seal system evidence and limits for review",
    ),
    "fluid-characterization-agent": (
        r"\b(?:plus[- ]fraction|heavy[- ]end|whitson (?:gamma|split)|"
        r"(?:pvt|fluid) (?:lab |laboratory )?reports?|contaminated (?:pvt |fluid )?samples?|"
        r"(?:fluid|oil|pvt|pedersen|whitson) characteri[sz]ation|"
        r"characteri[sz](?:e|ing)\b.*?\b(?:sample|fluid|oil|pvt|condensate|whitson|pedersen))\b",
        ("pvt-agent",),
        "sample and assay review",
    ),
    "artificial-lift-agent": (
        r"\b(?:(?:gas|artificial)[ -]lift|electric submersible pumps?|ESP)\b",
        ("pvt-agent",),
        "lift feasibility screen for review",
    ),
    "teg-dehydration-agent": (
        r"(?s)\A(?=.*\b(?:TEG|triethylene[ -]glycol)\b)"
        r"(?=.*\b(?:dehydrat|dry|dew[ -]?point|regenerat|recycl|absor|stripp|plant|still|contactor))",
        ("pvt-agent",),
        "dehydration and regeneration study for review",
    ),
    "ccs-transport-agent": (
        rf"\b(?:{CARBON}[ -]{TRANSPORT}|{TRANSPORT} (?:of |for )?(?:dense )?{CARBON})\b",
        ("pvt-agent",),
        "CO2 transport margins for review",
    ),
    "reservoir-to-facility-screening-agent": (
        r"reservoir|well|tie.in|subsea|field",
        ("pvt-agent",),
        "host inlet",
    ),
    "hydrate-screening-agent": (
        r"\bhydrates?\b",
        ("pvt-agent",),
        "hydrate equilibrium margins for review",
    ),
    "flow-assurance-engineer-agent": (
        r"wax|flow[ -]assurance",
        ("pvt-agent",),
        "operating margins",
    ),
    "process-engineer-agent": (
        r"process|separator|separation|compress|export|plant",
        ("pvt-agent",),
        "balanced process",
    ),
    "production-optimization-agent": (
        r"optim|constraint|capacity|bottleneck|screen",
        ("process-engineer-agent",),
        "feasible operating points",
    ),
    "mechanical-design": (
        (
            r"\b(?:equipment (?:design|sizing|dimensions|weight)|mechanical design|"
            r"size (?:the )?equipment|dimensions and weight|utstyrsdesign|"
            r"dimensjonering av utstyr|dimensjoner og vekt)\b"
        ),
        (),
        "Save tagged dimensions, weights, units and assumptions in equipment.json.",
    ),
    "plant-layout-study": (
        (
            r"\b(?:plot[ -]?plan|(?:plant|process|equipment|site) layout|"
            r"situasjonsplan|anleggsplan|utstyrsplassering|anleggslayout)\b"
        ),
        ("mechanical-design",),
        "Use equipment.json to prepare layout.json with matching tags, positions and clearances.",
    ),
    "process-plant-3d-design-agent": (
        r"\b(?:3[ -]?d (?:process )?plant (?:concept )?design|"
        r"(?:process )?plant 3[ -]?d (?:concept )?design|"
        r"design (?:a |the )?(?:modular )?3[ -]?d (?:process )?plant|"
        r"3[ -]?d[ -]?design av (?:et )?prosessanlegg)\b",
        ("plant-layout-study",),
        "Use the tagged model and layout to prepare a 3D concept, registers and gaps for review.",
    ),
    "onshore-pipeline-design-agent": (
        r"\b(?:onshore (?:gas |oil )?pipelines?|landbasert(?:e)? rørledning(?:er)?)\b",
        (),
        "Record route sources and design scenarios. Check native method availability before computing.",
    ),
    "human-writing-agent": (
        r"\b(?:edit|polish|proofread|rewrite) (?:the |my |this )?"
        r"(?:english |engineering |technical )?(?:draft|report|manuscript|paper)\b",
        (),
        "Preserve technical findings, uncertainties and safety wording in the edited draft.",
    ),
    "engineering-3d-illustration-agent": (
        (
            r"\b(?:3[ -]?d[ -]?(?:model(?:l|s)?|illustration|illustrasjon)|"
            r"(?:plant|process) in 3d|(?:anlegget|prosessen) i 3d)\b"
        ),
        ("plant-layout-study",),
        "Read equipment.json and layout.json. Flag missing inputs before rendering the illustration.",
    ),
    "process-study-report": (r"report|diagram|pfd|deliverable", (), "study report"),
}


def characterization_handoff(request):
    """Name the packaged toolkit's methods without choosing a model for the user."""
    methods = [
        method
        for method in ("Pedersen", "Whitson")
        if re.search(r"\b" + method + r"\b", request, re.I)
    ]
    handoff = {
        "requested_methods": methods,
        "on_hold": "QC report only. Do not issue an EOS or start downstream calculations.",
        "resume": "Replan downstream work after independent sample and fluid review.",
        "status": "sample_review_required" if methods else "method_required",
        "toolkit": "neqsim/toolkit/pvt_study.py",
        "qualified_plus_fraction_methods": ["Pedersen", "Whitson Gamma Model"],
    }
    if "Whitson" in methods:
        # The toolkit takes both gamma parameters from the study. It has no defaults.
        handoff["method_inputs_required"] = ["gamma_alpha", "gamma_eta_g_mol"]
    return handoff


class NoStudyIntent(ValueError):
    """Only an unmatched request may fall back to general catalog search."""


# The public catalog uses English terms. Expand Norwegian engineering compounds
# for matching only. Keep the original request for receipts and execution.
ROUTING_ALIASES = (
    (r"fase(?:diagram(?:met|mer)?|konvolutt(?:en)?)", "phase envelope"),
    (r"hydratmargin(?:en|er)?", "hydrate margin"),
    (r"separasjonsanlegg(?:et)?", "separation"),
    (r"(?:gass)?kompressor(?:en|er|ene)?", "compressor"),
    (r"(?:re)?kompresjon(?:en)?", "compression"),
    (r"kompressoreffekt(?:en)?", "compressor power"),
    (r"effekt(?:en)?", "power"),
    (r"utløpstemperatur(?:en)?", "discharge temperature"),
    (r"gassrørledning(?:en|er|ene)?", "gas pipeline"),
    (r"trykkfall(?:et)?", "pressure drop"),
    (r"(?:gass)?tørking(?:en)?", "dehydration"),
    (r"trietylenglykol", "triethylene glycol"),
    (r"pvt[- ]rapport(?:en|er)?", "PVT report"),
    (r"prosessrapport(?:en|er)?", "process report"),
    (r"varmeveksler(?:en|e)?", "heat exchanger"),
    (r"varmeoverføring(?:en)?", "heat transfer"),
    (r"3[ -]?d[ -]?modell(?:en|er|ene)?", "3D model"),
)


def routing_text(request):
    """Return the same search vocabulary for the planner and catalog."""
    for pattern, term in ROUTING_ALIASES:
        request = re.sub(r"\b" + pattern + r"\b", term, request, flags=re.IGNORECASE)
    return request


def plan(request, refs=REFS):
    original = request
    request = routing_text(request)
    registry = Registry(refs)

    def compact(row):
        return {
            "id": row["id"],
            "revision": row["revision"],
            "calculation_basis": row["calculation_basis"],
            "source": row["repo"] + "/" + row["path"],
        }

    wanted = {
        name
        for name, (pattern, _, _) in ROLES.items()
        if re.search(pattern, request, re.I)
    }
    # Changing a tagged item requires the plant design workflow in addition
    # to the picture. Moving a label or moving a tag in a report does not.
    moving = "engineering-3d-illustration-agent" in wanted and re.search(
        r"\b(?:move|relocate|flytt)\s+(?:the\s+)?"
        r"(?:[a-z]+-\d+[a-z]?|compressor|separator(?:en)?|pump(?:en)?)\b"
        r"(?![- ](?:labels?|annotations?|etikett(?:en)?|tekst(?:en)?)\b)",
        request, re.IGNORECASE,
    )
    if moving:
        wanted.add("process-plant-3d-design-agent")
    # A joined production view uses solved well and separator results.
    # A field layout or a simulation grid has a different renderer.
    joined_view = (
        re.search(r"\b3[ -]?d\b", request, re.I)
        and re.search(r"\breservo(?:ir|ar)(?:et)?\b", request, re.I)
        and re.search(r"\b(?:topsides?|inlet[ -]separator|innløpsseparator(?:en)?|"
                      r"separator(?:en)?|plattform(?:en)?|platform)\b", request, re.I)
        and not re.search(r"\b(?:grid|corner.point|simulation grid|rutenett)\b", request, re.I)
    )
    if joined_view:
        wanted.add("reservoir-to-facility-screening-agent")
        wanted.discard("engineering-3d-illustration-agent")
    envelope = re.search(
        r"\b(?:phase[- ]envelopes?|cricondenbar|cricondentherm)\b", request, re.I
    )
    if envelope:
        wanted.add("pvt-agent")
    # Specialist screening is not a request to optimize production.
    screening = {"hydrate-screening-agent", "flow-assurance-engineer-agent",
                 "artificial-lift-agent", "ccs-transport-agent", "teg-dehydration-agent",
                 "rotating-equipment"}
    if wanted & screening and not re.search(r"optim|constraint|capacity|bottleneck", request, re.I):
        wanted.discard("production-optimization-agent")
    if "hydrate-screening-agent" in wanted:
        if wanted <= {
            "hydrate-screening-agent",
            "pvt-agent",
            "process-study-report",
        } and not re.search(r"pfd|process report", request, re.I):
            wanted.discard("process-study-report")
    # "Compressor" and "export" name the machine here, not a process study.
    if "rotating-equipment" in wanted and not re.search(
        r"process|separator|separation|plant", request, re.I
    ):
        wanted.discard("process-engineer-agent")
    specialist = "fluid-characterization-agent"
    if specialist in wanted:
        # A fluid report belongs to the PVT specialist. Do not schedule a
        # process study from words such as "well fluid" or "separator test".
        wanted = {specialist}
    elif wanted == {"pvt-agent", "process-study-report"} and (
        envelope
        or re.search(
            r"\b(?:phase compositions?|phase fractions?|fugacit(?:y|ies)|flash results?)\b",
            request,
            re.I,
        )
    ):
        wanted.remove("process-study-report")
    if not wanted:
        raise NoStudyIntent(
            "No supported study intent. Search the full catalog before selecting a specialist."
        )
    result = {}

    def add(name):
        if name in result:
            return
        _, deps, output = ROLES[name]
        dependencies = list(deps)
        if moving and name == "engineering-3d-illustration-agent":
            dependencies.append("process-plant-3d-design-agent")
        if moving and name == "process-plant-3d-design-agent":
            output = "Compare baseline and revised layout by tag and connection ID before rendering."
        if (
            name == "process-engineer-agent"
            and "reservoir-to-facility-screening-agent" in wanted
        ):
            dependencies.append("reservoir-to-facility-screening-agent")
        if name == "process-study-report":
            dependencies = list(result)
        for dep in dependencies:
            add(dep)
        repo = CORE if name in {
            "mechanical-design", "plant-layout-study", "process-study-report", "rotating-equipment"
        } else AGENTS
        selected = registry.resolve(repo, "agent", name)
        result[name] = {
            **compact(selected["workflow"]),
            "requires": dependencies,
            "handoff": output,
            "skills": [compact(row) for row in selected["required_skills"]],
        }

        if name == "reservoir-to-facility-screening-agent" and joined_view:
            for skill in (
                "neqsim-subsea-3d-illustration",
                "neqsim-engineering-3d-illustration",
                "neqsim-well-trajectory-anticollision",
                "neqsim-reservoir-to-topside-3d-illustration",
            ):
                resolved = registry.resolve(SKILLS, "skill", skill)
                for row in [*resolved["required_skills"], resolved["workflow"]]:
                    item = compact(row)
                    if item not in result[name]["skills"]:
                        result[name]["skills"].append(item)
            result[name]["handoff"] = (
                "Show the reservoir, well, flowline, riser and inlet separator together. "
                "Use solved pressures and temperatures and report each view's quality checks."
            )
        if name == "plant-layout-study":
            plot = registry.resolve(SKILLS, "skill", "neqsim-screening-plot-plan")
            for row in [*plot["required_skills"], plot["workflow"]]:
                item = compact(row)
                if item not in result[name]["skills"]:
                    result[name]["skills"].append(item)
        if name == "pvt-agent" and envelope and specialist not in wanted:
            # Resolve only when requested and preserve the community feed check.
            target = registry.resolve(CORE, "skill", "neqsim-phase-envelope")
            skills = result[name]["skills"]
            for row in [*target["required_skills"], target["workflow"]]:
                item = compact(row)
                if item not in skills:
                    skills.append(item)
            result[name]["handoff"] = "checked feed and PT phase envelope for review"

        if name == specialist:
            result["pvt-agent"][
                "handoff"
            ] = "sample evidence and contamination disposition"
            result[name]["intake"] = characterization_handoff(original)

    for name in ROLES:
        if name in wanted:
            add(name)
    return list(result.values())


def preflight(feed):
    from local_first import execute

    args = {
        "components": json.dumps(feed),
        "temperature": 353.15,
        "temperatureUnit": "K",
        "pressure": 160.0,
        "pressureUnit": "bara",
        "flashType": "TP",
        "eos": "SRK",
    }
    result = asyncio.run(execute("runFlash", args, allow_lab=False))
    if result["failed"]:
        raise ValueError(
            "Feed flash failed. Inspect local MCP response before continuing."
        )
    payload = json.loads(result["response"]["content"][0]["text"])
    if (
        payload["status"] != "success"
        or payload["provenance"]["converged"] is not True
        or payload["qualityGate"]["verdict"] != "passed"
        or payload["data"]["flash"]["model"] != "SRK"
    ):
        raise ValueError("Inconsistent SRK flash")
    return dict(
        route=result["route"],
        arguments=args,
        flash=payload["data"]["flash"],
        warnings=payload.get("warnings", []),
    )


def choose(cases, kw, kg_h):
    for case in cases:
        case["constraints"] = {
            "shaft_power": case["power_kW"] <= kw,
            "condensate_return": case["train"]["recycle_kg_h"] <= kg_h,
            "delivery": case["streams"]["Delivery"]["bara"] >= 95,
        }
    feasible = [r for r in cases if all(r["constraints"].values())]
    return (
        min(feasible, key=lambda r: r["power_kW"])["train"]["mp_bara"]
        if feasible
        else None
    )


def field(output, kw, kg_h):
    if not all(math.isfinite(x) and x > 0 for x in (kw, kg_h)):
        raise ValueError("Limits must be finite and positive")
    if output.exists():
        raise FileExistsError(output)
    # The study needs both local runtimes. Say so before starting either.
    try:
        version("neqsim")
    except PackageNotFoundError as exc:
        from mcp_session import WHEEL_RELEASE

        raise ImportError(
            f"the neqsim wheel is not installed. Run: pip install neqsim=={WHEEL_RELEASE}"
        ) from exc
    workflow = plan("reservoir to export process optimization report")
    # Start stdio before loading the Python binding or JVM.
    from field_data import FEED

    flash = preflight(FEED)
    from field_model import export, field_basis, gather
    from field_report import write_report

    basis = field_basis()
    study = {
        "schema": 1,
        "engine": version("neqsim"),
        "workflow": workflow,
        "feed": FEED,
        "inflow_basis": basis,
        "preflight": flash,
        "route": "local-jpype",
        "limits": {"kW": kw, "kg_h": kg_h, "min_bara": 95},
        "snapshots": [],
    }
    for pressure in (240, 220):
        inlet, streams = gather(pressure, basis)
        cases = [export(inlet, streams, mp) for mp in (8, 12, 16)]
        selected = choose(cases, kw, kg_h)
        study["snapshots"].append(
            dict(reservoir_bara=pressure, cases=cases, selected_mp_bara=selected)
        )
    encoded = json.dumps(study, indent=2, allow_nan=False)
    output.mkdir(parents=True)
    (output / "case.json").write_text(encoded + "\n", encoding="utf-8")
    write_report(study, output)
    return [s["selected_mp_bara"] for s in study["snapshots"]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan")
    mode.add_argument(
        "--field", type=Path, help="Run the fixed public field study in a new directory"
    )
    parser.add_argument("--power-kw", type=float, default=1800)
    parser.add_argument("--return-kg-h", type=float, default=2500)
    args = parser.parse_args()
    if args.field:
        try:
            selected = field(args.field, args.power_kw, args.return_kg_h)
        except FileExistsError as exc:
            sys.exit(f"Field study not run: output already exists: {exc}")
        except (RuntimeError, ImportError, OSError, ValueError) as exc:
            # One readable line for the host instead of a traceback.
            sys.exit(f"Field study not run: {exc}")
        print("Selected MP pressure (bara) at 240 and 220 bara", selected)
    else:
        print(json.dumps(plan(args.plan), indent=2))
