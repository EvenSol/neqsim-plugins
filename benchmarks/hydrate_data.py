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
# Same rows with the published ΔT_h (K) appended, including zeros for DW.
PAIRED_SHA256 = "5bb6e4b51844cea200fc9f6e8b66184e0e15b23c427119e15a42277d27698ebc"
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
        header = next(reader, None)
        basic = ["MEG_mass_pct", "pressure_MPa", "temperature_K"]
        if header not in (basic, [*basic, "suppression_K"]):
            raise ValueError(
                "Expected MEG_mass_pct,pressure_MPa,temperature_K[,suppression_K]"
            )
        for row in reader:
            if len(row) != len(header):
                raise ValueError("Incomplete Table 1 row")
            percent = int(row[0])
            if percent not in series:
                raise ValueError("Unexpected MEG series")
            series[percent].append(tuple(map(float, row[1:])))
    verify_series(series)
    return series


def verify_series(series):
    """Never label a modified in-memory series as the published observations."""
    canonical = json.dumps(series, separators=(",", ":"), allow_nan=False).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    if digest not in (REFERENCE_SHA256, PAIRED_SHA256):
        raise ValueError("Check Table 1 transcription, units and row order")
    return digest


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
        {
            "km": 3 * i + j,
            "pressure_bara": round(10 * (obs[0] + dp), 3),
            "temperature_C": 10,
        }
        for i, obs in enumerate(observations)
        for j, dp in enumerate((-U_MPA, 0, U_MPA))
    ]


def temperatures(observations, profile):
    predictions = []
    for point, result in zip(stations(observations), profile, strict=True):
        if (
            result["pressure_bara"],
            result["distance_km"],
            result["actualTemperature_C"],
        ) != (point["pressure_bara"], point["km"], point["temperature_C"]):
            raise ValueError("Misaligned hydrate measurement")
        t = result.get("hydrateTemperature_C")
        if type(t) not in (int, float) or not math.isfinite(t):
            raise ValueError("Missing hydrate temperature")
        predictions.append(t + 273.15)
    triples = [predictions[i : i + 3] for i in range(0, len(predictions), 3)]
    if any(not low <= center <= high for low, center, high in triples):
        raise ValueError("Nonmonotonic pressure sensitivity in measured range")
    return triples


def score(percent, observations, profile, control=None):
    predicted = temperatures(observations, profile)
    paired = percent != 0 and len(observations[0]) == 3
    if paired != (control is not None):
        raise ValueError(
            "Supply a matched water control only for inhibited suppression data"
        )
    water = temperatures(observations, control) if paired else None
    rows = []
    for i, obs in enumerate(observations):
        p, measured = obs[:2]
        low, center, high = predicted[i]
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
        if water is not None:
            # Table 1 reports positive suppression. Difference the two solves
            # at each *same* pressure. DW rows use other pressures. Adding the
            # reported ΔT_h to T_measured gives an implied reference, not a
            # second measurement. Thus e_treated = e_reference - e_suppression.
            w_low, w_center, w_high = water[i]
            rows[-1]["suppression"] = {
                "reported_K": obs[2],
                "predicted_K": w_center - center,
                "signed_error_K": w_center - center - obs[2],
                "water_prediction_K": w_center,
                "water_reference_error_K": w_center - (measured + obs[2]),
                "pressure_endpoints_K": [w_low - low, w_high - high],
            }
    errors = [abs(r["signed_error_K"]) for r in rows]
    result = {
        "nominal_aqueous_MEG_mass_pct": percent,
        "rows": rows,
        "mean_absolute_error_K": mean(errors),
        "maximum_absolute_error_K": max(errors),
        "overlap_count": sum(r["instrument_overlap"] for r in rows),
    }

    if paired:
        result["mean_signed_suppression_error_K"] = mean(
            r["suppression"]["signed_error_K"] for r in rows
        )
    return result


async def compare_measurements(call, series):
    # Use the same verified local runner as the rest of the study. Gas
    # loading is a simulation assumption. Do not pool sensitivity cases
    # with the 15 experimental observations.
    digest = verify_series(series)
    paired = digest == PAIRED_SHA256
    output = {
        "doi": DOI,
        "numeric_rows_sha256": digest,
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
            control = None
            if paired and percent:
                # Keep pressure, methane loading and water fixed. Remove only MEG.
                untreated = {**args, "components": feed(0, ratio)}
                water = await call(
                    "runFlowAssurance", flowAssuranceJson=json.dumps(untreated)
                )
                control = water["profile"]
            output[key].append(score(percent, observations, data["profile"], control))
    return output
