"""Run the public wet-gas lab and save a machine-readable replay and worked answer."""

import argparse
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

# Hosts that set PYTHONSAFEPATH=1 (or run python -P) omit the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))


def material_balance(result, *, pressure_bara=40.0):
    """Check normalized phase amounts and compositions on the wet-gas basis."""

    def normalized(values):
        return (
            all(
                isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 1
                for x in values
            )
            and abs(math.fsum(values) - 1) <= 1e-8
        )

    phases = {p["phase"]: p for p in result["phases"]}
    if len(result["phases"]) != 2 or set(phases) != {"gas", "aqueous"}:
        raise ValueError("Expected gas and aqueous phases for the lab")
    feed = result["feed_mole_fraction"]
    if (
        feed != {"methane": 0.9, "water": 0.1}
        or result["pressure_bara"] != pressure_bara
    ):
        raise ValueError("Unexpected input basis")
    if not normalized([p["mole_fraction"] for p in phases.values()]):
        raise ValueError("Invalid phase fractions")
    for phase in phases.values():
        composition = phase["composition"]
        if set(composition) != set(feed) or not normalized(composition.values()):
            raise ValueError("Invalid phase composition")
    errors = {}
    for component, z in feed.items():
        recovered = math.fsum(
            p["mole_fraction"] * p["composition"][component] for p in phases.values()
        )
        errors[component] = recovered - z
        if abs(errors[component]) > 1e-8:
            raise ValueError(f"Component balance failed for {component}")
    return errors


def check(result):
    """Check this specific two-phase case before interpreting water content."""
    errors = material_balance(result)
    phases = {p["phase"]: p for p in result["phases"]}
    deviations = {}
    for component in errors:
        # At common pressure the pressure factor cancels in f_g / f_aq.
        activities = [
            p["composition"][component] * p["fugacity_coefficients"][component]
            for p in phases.values()
        ]
        if not all(math.isfinite(a) and a > 0 for a in activities):
            raise ValueError("Non-positive or non-finite fugacity")
        deviations[component] = abs(activities[0] - activities[1]) / max(activities)
        if deviations[component] > 1e-5:
            raise ValueError(f"Closure or fugacity mismatch for {component}")
    return {
        "component_residual_mol_per_mol_feed": errors,
        "relative_fugacity_mismatch": deviations,
        "gas_water_ppm_mol_wet": 1e6 * phases["gas"]["composition"]["water"],
    }


def study():
    """Separate direct numerical reference for the package benchmark."""
    from flash import methane_water_flash

    results = []
    for c in (20, 25, 30):
        case = methane_water_flash(273.15 + c)
        results.append({**case, **check(case), "temperature_C": c})
    values = [r["gas_water_ppm_mol_wet"] for r in results]
    if not values[0] < values[1] < values[2]:
        raise ValueError("Unexpected water trend for this case")
    return results


def worksheet(rows):
    """Use only the physical fields shared by both capture routes."""
    results = []
    for c, row in zip((20, 25, 30), rows, strict=True):
        if row["temperature_K"] != 273.15 + c:
            raise ValueError("Unexpected lab temperature")
        if row.get("warnings") or row.get("applicability_warnings"):
            raise ValueError("Review flash warnings before issuing an answer key")
        phases = {p["phase"]: p for p in row["phases"]}
        results.append(
            {
                **row,
                "temperature_C": c,
                "gas_water_ppm_mol_wet": 1e6 * phases["gas"]["composition"]["water"],
            }
        )
    values = [r["gas_water_ppm_mol_wet"] for r in results]
    if not values[0] < values[1] < values[2]:
        raise ValueError("Unexpected water trend for this case")
    return results


def write_lab(folder, results, receipt, engine):
    (folder / "receipt.json").write_text(
        json.dumps(receipt, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    exercise = Path(__file__).resolve().parents[1] / "references/water-lab.md"
    (folder / "exercise.md").write_bytes(exercise.read_bytes())
    (folder / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    lines = [
        "# Wet gas at 40 bara",
        "",
        f"NeqSim {engine} via `{receipt['route']}`. SRK-CPA (Statoil), rule 10. "
        "Feed is 90 mol% methane and 10 mol% water.",
        "",
        "| °C | Gas water, wet molar ppm | Gas mole fraction | Max absolute component residual (mol/mol) |",
        "|---:|---:|---:|---:|",
    ]
    for r in results:
        beta = next(p["mole_fraction"] for p in r["phases"] if p["phase"] == "gas")
        err = max(map(abs, r["component_residual_mol_per_mol_feed"].values()))
        lines.append(
            f'| {r["temperature_C"]} | {r["gas_water_ppm_mol_wet"]:.2f} | {beta:.8f} | {err:.2e} |'
        )
    p = results[0]["phases"]
    terms = " + ".join(
        f'{x["mole_fraction"]:.9f} × {x["composition"]["water"]:.9f}' for x in p
    )
    mid = results[1]
    aq = next(p for p in mid["phases"] if p["phase"] == "aqueous")
    methane_in = mid["feed_mole_fraction"]["methane"]
    dissolved = aq["mole_fraction"] * aq["composition"]["methane"]
    slope = (
        results[-1]["gas_water_ppm_mol_wet"] - results[0]["gas_water_ppm_mol_wet"]
    ) / 10
    lines.extend(
        [
            "",
            "## Check the prediction",
            "",
            "At fixed pressure, heating raises the equilibrium vapor pressure of water. "
            "While liquid water remains, the gas takes up more water. "
            f"From 20 to 30 °C the mean increase is {slope:.2f} wet molar ppm per kelvin. "
            "This is a secant over the simulated interval.",
            "",
            "## Reconstruct one mole of feed",
            "",
            f"Water balance at 20 °C on a one-mole basis: {terms} ≈ 0.100000 mol. "
            "Most of the feed water is liquid. Wet gas ppm counts water per million "
            "moles of gas, including its water.",
            "",
            f"At 25 °C, {mid['gas_water_ppm_mol_wet']/1e6:.10f} × 10⁶ "
            f"= {mid['gas_water_ppm_mol_wet']:.2f} wet molar ppm.",
            "",
            f"Dissolved methane at 25 °C is {aq['mole_fraction']:.9f} mol aqueous phase "
            f"× {aq['composition']['methane']:.9f} mol methane/mol aqueous phase "
            f"= {dissolved:.9f} mol. Dividing by {methane_in:.2f} mol inlet methane gives "
            f"{dissolved/methane_in:.8f} or **{100*dissolved/methane_in:.5f}%** of inlet methane.",
            "",
            "## What would validate the result?",
            "",
            "Both component balances close within 1e-8 mol per mol feed. "
            "This checks bookkeeping. Compare against independent measurements of "
            "equilibrium wet gas water mole fraction over liquid water at 40 bara "
            "and each temperature, with the same gas composition and documented "
            "measurement uncertainty. This run alone cannot establish physical accuracy.",
            "",
            f"Replay file `case.json` · SHA-256 `{receipt['artifact_sha256']}`",
        ]
    )
    (folder / "solution.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    values = [r["gas_water_ppm_mol_wet"] for r in results]
    scale = math.ceil(max(values) / 200) * 200
    points = [(90 + 190 * i, 270 - 200 * v / scale) for i, v in enumerate(values)]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 560 340" role="img">',
        "<title>Water in saturated methane at 40 bara, wet molar ppm versus temperature</title>",
        '<rect width="560" height="340" fill="white"/>',
        '<g font-family="sans-serif" fill="#143248" text-anchor="middle">',
        '<text x="280" y="26">Gas water at 40 bara · wet molar ppm</text>',
        '<path d="M65 70 V270 H510" stroke="#143248" fill="none"/>',
        f'<text x="35" y="75">{scale}</text><text x="35" y="275">0</text>',
        '<polyline fill="none" stroke="#007772" stroke-width="3" points="'
        + " ".join(f"{x},{y}" for x, y in points)
        + '"/>',
    ]
    for (x, y), r in zip(points, results, strict=True):
        svg.extend(
            [
                f'<circle cx="{x}" cy="{y}" r="5" fill="#007772"/>',
                f'<text x="{x}" y="{y-14}">{r["gas_water_ppm_mol_wet"]:.1f}</text>',
                f'<text x="{x}" y="300">{r["temperature_C"]} °C</text>',
            ]
        )
    (folder / "water.svg").write_text("\n".join(svg + ["</g></svg>"]), encoding="utf-8")


def capture_lab(output, trial=None, *, allow_offline_jpype=False):
    # The replay client also imports this module for the component balance.
    from replay_water import RELEASE, WHEEL_RELEASE, run

    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "worked"
        stage.mkdir()
        receipt, rows = run(
            stage / "case.json",
            None,
            trial=trial,
            allow_offline_jpype=allow_offline_jpype,
        )
        engine = WHEEL_RELEASE if receipt.get("route") == "local-jpype" else RELEASE
        write_lab(stage, worksheet(rows), receipt, engine)
        stage.rename(output)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "output", type=Path, help="new directory for the worked solution"
    )
    parser.add_argument(
        "--trial", help="public ID issued by replay_water.py --new-trial"
    )
    parser.add_argument(
        "--allow-offline-jpype",
        action="store_true",
        help="allow the pinned wheel for a tagged lab only if the offline runner is missing",
    )
    args = parser.parse_args()
    try:
        receipt = capture_lab(
            args.output, args.trial, allow_offline_jpype=args.allow_offline_jpype
        )
    except (
        ValueError,
        ImportError,
        OSError,
        RuntimeError,
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
    ) as exc:
        parser.exit(1, f"Lab failed: {exc}\n")
    print(json.dumps(receipt))
