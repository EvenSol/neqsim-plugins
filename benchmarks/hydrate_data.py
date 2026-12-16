"""Case 03 experimental screen. Keep it separate from same-engine parity."""

import csv
import hashlib
import json
import math
from statistics import mean

# Semenov et al., Data in Brief (2023), Table 1, DW, MEG10 and MEG20.
# https://pmc.ncbi.nlm.nih.gov/articles/PMC9876827/
# (MPa absolute, K). Use only the first three series, entirely above
# 273.15 K. The paper refers to a companion study for exact compositions.
DOI = "10.1016/j.dib.2023.108892"
REFERENCE_SHA256 = "81802ed6a377ff7b9e9f0f17a676c304ab89619c890b645cabccad0b00749472"
# Table 1 footnotes a and b, expanded uncertainties (coverage factor 2).
U_K = 0.1
U_MPA = 0.02


def load_measurements(path):
    """Check the local Table 1 transcription before starting any tool.

    Hash canonical numeric rows so line endings and trailing zeros are
    immaterial. Reject changed units, missing rows or a different dataset.
    """
    series = {0: [], 10: [], 20: []}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader, None) != ["MEG_mass_pct", "pressure_MPa", "temperature_K"]:
            raise ValueError("Expected MEG_mass_pct,pressure_MPa,temperature_K")
        for label, p, t in reader:
            percent = int(label)
            if percent not in series:
                raise ValueError("Unexpected MEG series")
            series[percent].append((float(p), float(t)))
    canonical = json.dumps(series, separators=(",", ":"), allow_nan=False).encode()
    if hashlib.sha256(canonical).hexdigest() != REFERENCE_SHA256:
        raise ValueError("Check Table 1 transcription, units and row order")
    return series


def feed(percent, ratio):
    """One mole of water. The MEG percentage excludes the gas."""
    components = {"methane": ratio, "water": 1}
    if percent:
        components["MEG"] = percent / (100 - percent) * 18.01528 / 62.068
    return components


def stations(observations):
    # Distance indexes the experiments, not an actual hydraulic path.
    # Start every flash at the same T, independent of the measurement.
    return [
        {"km": 3 * i + j, "pressure_bara": round(10 * (p + dp), 3), "temperature_C": 10}
        for i, (p, _) in enumerate(observations)
        for j, dp in enumerate((-U_MPA, 0, U_MPA))
    ]


def score(percent, observations, profile):
    predictions = []
    for point, result in zip(stations(observations), profile, strict=True):
        if (
            result["pressure_bara"],
            result["distance_km"],
            result["actualTemperature_C"],
        ) != (point["pressure_bara"], point["km"], point["temperature_C"]):
            raise ValueError("Misaligned hydrate measurement")
        t = result["hydrateTemperature_C"] + 273.15
        if not math.isfinite(t):
            raise ValueError("Missing hydrate temperature")
        predictions.append(t)
    rows = []
    for i, (p, measured) in enumerate(observations):
        low, center, high = predictions[3 * i : 3 * i + 3]
        if not low <= center <= high:
            raise ValueError("Nonmonotonic pressure sensitivity in measured range")
        rows.append(
            {
                "pressure_MPa": p,
                "measured_K": measured,
                "predicted_K": center,
                "signed_error_K": center - measured,
                "pressure_sensitivity_K": [low, high],
                "instrument_overlap": low - U_K <= measured <= high + U_K,
            }
        )
    errors = [abs(r["signed_error_K"]) for r in rows]
    return {
        "nominal_aqueous_MEG_mass_pct": percent,
        "rows": rows,
        "mean_absolute_error_K": mean(errors),
        "maximum_absolute_error_K": max(errors),
        "overlap_count": sum(r["instrument_overlap"] for r in rows),
    }


async def compare_measurements(call, series):
    # Use the same verified local runner as the rest of the study. Gas
    # loading is a simulation assumption. Do not pool sensitivity cases
    # with the 15 experimental observations.
    output = {
        "doi": DOI,
        "numeric_rows_sha256": REFERENCE_SHA256,
        "table": 1,
        "expanded_uncertainty_K": U_K,
        "expanded_uncertainty_MPa": U_MPA,
        "coverage_factor": 2,
        "status": "screening_only",
        "primary_methane_per_water_mol": 9,
        "sensitivity_methane_per_water_mol": 1,
    }
    for key, ratio in (("primary", 9), ("loading_sensitivity", 1)):
        output[key] = []
        for percent, observations in series.items():
            args = {
                "model": "CPA",
                "analysis": "hydrateRiskMap",
                "components": feed(percent, ratio),
                "profilePoints": stations(observations),
            }
            data = await call("runFlowAssurance", flowAssuranceJson=json.dumps(args))
            output[key].append(score(percent, observations, data["profile"]))
    return output
