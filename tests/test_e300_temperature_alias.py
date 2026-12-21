"""Focused E300 JSON/XML temperature-key compatibility checks."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/neqsim/skills/neqsim/scripts"
REFERENCES = ROOT / "plugins/neqsim/skills/neqsim/references"
sys.path.insert(0, str(SCRIPTS))

import e300_case as case


def canonical_model(property_name="outTemperature"):
    return {
        "fluid": {
            "e300FilePath": "e300-train.e300",
            "temperature": 353.15,
            "pressure": 50.0,
        },
        "process": [
            {
                "type": "Stream",
                "name": "feed",
                "properties": {"flowRate": [10000.0, "kg/hr"]},
            },
            {
                "type": "Cooler",
                "name": "cooler",
                "inlet": "feed",
                "properties": {property_name: [313.15, "K"]},
            },
        ],
    }


class TemperaturePropertyAliases(unittest.TestCase):
    def test_core_canonical_out_temperature_round_trips_to_json_and_xml(self):
        model = canonical_model()
        compact = case.native_spec(model, "e300-train.e300", {})

        self.assertEqual(compact["process"][1]["outTemperature"], "313.15 K")
        self.assertNotIn("outletTemperature", compact["process"][1])

        for kind in ("json", "xml"):
            decoded = case.parse(case.export_spec(compact, kind))
            self.assertEqual(case.definition(decoded, "e300-train.e300"), model)

    def test_legacy_outlet_temperature_normalizes_without_changing_value(self):
        legacy = canonical_model("outletTemperature")
        compact = case.native_spec(legacy, "e300-train.e300", {})

        self.assertEqual(compact["process"][1]["outTemperature"], "313.15 K")
        self.assertEqual(case.definition(compact, "e300-train.e300"), canonical_model())

    def test_compact_legacy_alias_is_accepted_but_both_aliases_fail(self):
        legacy = {
            "temperature": "80 C",
            "pressure": "50 bara",
            "process": [
                {"type": "Stream", "name": "feed", "flowRate": "10000 kg/hr"},
                {
                    "type": "Cooler",
                    "name": "cooler",
                    "inlet": "feed",
                    "outletTemperature": "40 C",
                },
            ],
        }
        canonical = json.loads(json.dumps(legacy))
        canonical["process"][1]["outTemperature"] = canonical["process"][1].pop(
            "outletTemperature"
        )

        self.assertEqual(
            case.definition(legacy, "e300-train.e300"),
            case.definition(canonical, "e300-train.e300"),
        )

        ambiguous = json.loads(json.dumps(canonical))
        ambiguous["process"][1]["outletTemperature"] = "313.15 K"
        with self.assertRaisesRegex(
            ValueError, "both outTemperature and outletTemperature"
        ):
            case.definition(ambiguous, "e300-train.e300")


if __name__ == "__main__":
    unittest.main()
