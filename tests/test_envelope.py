"""Negative controls for the fixed case 02 interface comparison."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
from flow import GAS, compare_envelope


class EnvelopeComparison(unittest.TestCase):
    def test_inconsistent_state_or_basis(self):
        def point(t, p):
            return dict(temperature_K=t, temperature_C=t - 273.15, pressure_bara=p)

        data = dict(
            model="SRK",
            feed={"basis": "mole_fraction", "components": GAS},
            numberOfPoints=2,
            envelope=[
                dict(point(190, 2), branch="dew"),
                dict(point(110, 3), branch="bubble"),
            ],
            criticalPoints={
                "criticalPoint": point(220, 71),
                "cricondenbar": point(240, 85),
                "cricondentherm": point(270, 65),
            },
        )
        ref = [
            ("dew", 190, 2),
            ("bubble", 110, 3),
            ("criticalPoint1", 220, 71),
            ("cricondenbar", 240, 85),
            ("cricondentherm", 270, 65),
        ]
        self.assertEqual(compare_envelope(data, ref)["max_abs_K"], 0)
        for path, value in (
            (("feed", "basis"), "mass_fraction"),
            (("model",), "PR"),
            (("numberOfPoints",), 3),
            (("envelope", 0, "branch"), "bubble"),
            (("envelope", 0, "temperature_C"), 190),
            (("envelope", 1, "pressure_bara"), float("nan")),
            (("criticalPoints", "cricondenbar", "pressure_bara"), 8.5),
        ):
            with self.subTest(path=path):
                changed = deepcopy(data)
                parent = changed
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                with self.assertRaises(ValueError):
                    compare_envelope(changed, ref)
        with self.assertRaises(ValueError):
            compare_envelope(data, ref[:-1])


if __name__ == "__main__":
    unittest.main()
