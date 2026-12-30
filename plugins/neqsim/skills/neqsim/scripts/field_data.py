"""Invented volatile-oil benchmark, mole fractions (not laboratory data)."""

FEED = {
    "methane": 0.62,
    "ethane": 0.08,
    "propane": 0.08,
    "n-butane": 0.06,
    "n-heptane": 0.08,
    "nC10": 0.08,
}


# Illustrative study assumptions, not measured or gas-PI conversions.
LIQUID_PI_SM3_DAY_BAR = {"A": 15.0, "B": 12.0}
BOTTOMHOLE_BARA = 160.0
RESERVOIR_TEMPERATURE_K = 353.15
STOCK_TANK_TEMPERATURE_K = 288.15
STOCK_TANK_BARA = 1.01325
