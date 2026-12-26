"""Exercise compact E300 cases offline or against the extracted distribution."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/neqsim/skills/neqsim/scripts"
sys.path.insert(0, str(SCRIPTS))
import e300_case as case
from mcp_session import WHEEL_RELEASE

DECK = Path(__file__).parent / "fixtures" / "synthetic.e300"
FEED = {"temperature": "80 C", "pressure": "50 bara"}
XML = b'<simulation temperature="353.15 K" pressure="50 bara" flowRate="10000 kg/hr" separator="HP"/>'


def unexpected_warnings(result):
    """These cases give no equipment sizes, and the server may say so."""
    return [
        w
        for w in result.get("warnings") or []
        if not w.startswith("EQUIPMENT_NOT_SIZED:")
    ]


class PortableCase(unittest.TestCase):
    def test_move_and_cleanup(self):
        data = DECK.read_bytes().replace(b"\n", b"\r\n")
        record = case.pack(case.parse(XML), data)
        paths = []

        def capture(tool, args):
            self.assertEqual(tool, "runProcess")
            model = args["processJson"]
            path = Path(model["fluid"]["e300FilePath"])
            paths.append(path)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(model["process"][1]["name"], "HP")
            self.assertEqual(
                model["process"][0]["properties"]["flowRate"], [10000, "kg/hr"]
            )
            return "ok"

        self.assertEqual(case.replay(json.loads(json.dumps(record)), capture), "ok")
        self.assertFalse(paths[0].exists())

    def test_inline_replay_has_no_path_or_temp_file(self):
        data = DECK.read_bytes().replace(b"\n", b"\r\n")
        record = case.pack(case.parse(XML), data)

        def capture(tool, args):
            self.assertEqual(tool, "runProcess")
            model = args["processJson"]
            fluid = model["fluid"]
            self.assertNotIn("e300FilePath", fluid)
            self.assertEqual(set(fluid["e300"]), {"text", "sha256"})
            self.assertEqual(fluid["e300"]["text"].encode("utf-8"), data)
            self.assertEqual(fluid["e300"]["sha256"], record["sha256"])
            self.assertEqual(model["process"][1]["name"], "HP")
            return "ok"

        with mock.patch.object(
            case.tempfile,
            "TemporaryDirectory",
            side_effect=AssertionError("inline replay created a temporary directory"),
        ):
            self.assertEqual(case.replay(record, capture, inline=True), "ok")

    def test_compact_equivalence(self):
        spec = case.parse(b'<simulation temperature="80 C" pressure="50 bara"/>')
        self.assertEqual(spec, case.parse(json.dumps(FEED).encode()))
        model = case.definition(spec, "test")
        self.assertEqual(model["fluid"]["temperature"], 353.15)
        self.assertEqual(len(model["process"]), 1)

    def test_reject_loss_and_external_references(self):
        for extra in (
            {"path": "/tmp/x"},
            {"pressure": "50 barg"},
            {"pressure": "nan bara"},
            {"temperature": "-274 C"},
            {"flowRate": "1 kg/h"},
        ):
            with self.assertRaises(ValueError):
                case.pack(dict(FEED, **extra), DECK.read_bytes())
        for spec in (
            b'{"x":1,"x":2}',
            b"<!DOCTYPE x><simulation/>",
            b"<simulation><x/></simulation>",
        ):
            with self.assertRaises(ValueError):
                case.parse(spec)
        with self.assertRaises(ValueError):
            case.pack(FEED, b"INCLUDE\nsecret /")
        record = case.pack(FEED, DECK.read_bytes())
        for extra in ({"release": "old"}, {"e300": "modified"}, {"path": "/tmp/file"}):
            with self.assertRaises(ValueError):
                case.replay(dict(record, **extra), self.fail)

    @unittest.skipUnless(
        os.environ.get("NEQSIM_CASE_SCRIPTS"), "requires the Java MCP release"
    )
    def test_fresh_process_without_source(self):
        script = Path(os.environ["NEQSIM_CASE_SCRIPTS"]).resolve() / "e300_case.py"
        rich = (
            DECK.read_bytes().split(b"\nZI\n")[0]
            + b"\nZI\n0.7000\n0.1000\n0.1500\n0.0500 /\n\nBIC\n0.0\n0.0 0.0\n0.0 0.0 0.0 /\n"
        )
        for spec, deck in (
            (json.dumps(FEED).encode(), DECK.read_bytes()),
            (XML, DECK.read_bytes()),
            (XML, rich),
        ):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "input").write_bytes(spec)
                (root / "deck").write_bytes(deck)
                command = [sys.executable, "-PS", script]
                subprocess.check_call(
                    command + ["save", "input", "deck", "saved"], cwd=root
                )
                (root / "input").unlink()
                (root / "deck").unlink()
                raw = subprocess.check_output(command + ["run", "saved"], cwd=root)
                result = json.loads(json.loads(raw)["content"][0]["text"])
                self.assertEqual(result["status"], "success")
                self.assertTrue(result["provenance"]["converged"])
                report = result["report"]
                self.assertEqual("HP" in report, spec == XML)
                self.assertEqual(report["massBalanceEvidence"]["failedUnitCount"], 0)
                if deck == rich:
                    self.check_two_phase(report["HP"])
                    continue
                feed = report["feed"]
                # Direct runProcess reference at 353.15 K and 50 bara (#5532), same on 3.31.0 and 3.32.0.
                density = feed["properties"]["overall"]["density"]
                self.assertEqual(density["unit"], "kg/m3")
                self.assertAlmostEqual(
                    float(density["value"]), 669.3222482651192, places=6
                )
                for key, z in {
                    "methane": 0.01,
                    "propane": 0.04,
                    "PS1": 0.55,
                    "PS2": 0.4,
                }.items():
                    self.assertAlmostEqual(
                        float(feed["composition"]["overall"][key]["value"]),
                        z,
                        places=12,
                    )

    def check_two_phase(self, separator):
        # Reference from direct file input at 353.15 K, 50 bara and 10000 kg/hr.
        def flows(port):
            stream = separator[port]
            props = stream["properties"]["overall"]

            def value(name, unit):
                self.assertEqual(props[name]["unit"], unit)
                return float(props[name]["value"])

            mass = value("density", "kg/m3") * value("flow rate", "m3/hr")
            molar = mass / value("molar mass", "kg/mol")
            return mass, {
                k: molar * float(v["value"])
                for k, v in stream["composition"]["overall"].items()
            }

        total, feed = flows("feed")
        vapor, gas = flows("gas")
        oil, liquid = flows("liquid")
        self.assertAlmostEqual(total, 10000, places=5)
        self.assertAlmostEqual(vapor, 33.927551375086374 * 73.219849738319, places=4)
        self.assertAlmostEqual(vapor + oil, total, places=5)
        self.assertEqual(set(feed), {"methane", "propane", "PS1", "PS2"})
        for name, amount in feed.items():
            self.assertAlmostEqual(
                gas[name] + liquid[name], amount, delta=amount * 1e-7
            )


class PortableTrain(unittest.TestCase):
    def setUp(self):
        self.scripts = Path(os.environ.get("NEQSIM_CASE_SCRIPTS", SCRIPTS)).resolve()
        self.example = self.scripts.parent / "references" / "e300-train.xml"
        self.spec = case.parse(self.example.read_bytes())

    def test_equivalent_formats(self):
        native = case.definition(self.spec, "deck")
        self.assertEqual(
            self.spec, case.parse(self.example.with_suffix(".json").read_bytes())
        )
        self.spec["process"][5]["isentropicEfficiency"] = 0.75
        for item in (self.spec, FEED, case.parse(XML)):
            for fmt in ("xml", "json"):
                back = case.parse(case.export_spec(item, fmt))
                self.assertEqual(
                    case.definition(item, "deck"), case.definition(back, "deck")
                )
        self.assertEqual(native, case.definition(self.spec, "deck"))

    def test_reject_ambiguous_equipment(self):
        for index, change in (
            (0, {"flowRate": "1000 Sm3/hr"}),
            (0, {"e300FilePath": "/tmp/other"}),
            (1, {"name": "FEED"}),
            (1, {"name": "a.out"}),
            (2, {"inlet": "HP"}),
            (2, {"outletPressure": "10 barg"}),
            (3, {"inlet": "HP.liquid"}),
            (3, {"outletTemperature": "-1 K"}),
            (4, {"type": "Calculator"}),
            (5, {"isentropicEfficiency": True}),
            (5, {"isentropicEfficiency": "NaN"}),
            (5, {"isentropicEfficiency": 1.01}),
            (6, {"inlet": "absent"}),
        ):
            with self.subTest(index=index, change=change):
                spec = case.parse(self.example.read_bytes())
                spec["process"][index].update(change)
                with self.assertRaisesRegex(ValueError, f"process\\[{index}\\]"):
                    case.definition(spec, "deck")
        for xml in (
            b'<simulation><Stream type="Heater"/></simulation>',
            b"<simulation><Stream/>ignored</simulation>",
            b"<simulation><Stream><nested/></Stream></simulation>",
        ):
            with self.assertRaises(ValueError):
                case.parse(xml)

    def test_failed_call_cleans_up(self):
        captured = []

        def fail(tool, args):
            captured.append(Path(args["processJson"]["fluid"]["e300FilePath"]))
            raise RuntimeError("engine failed")

        with self.assertRaises(RuntimeError):
            case.replay(case.pack(self.spec, DECK.read_bytes()), fail)
        self.assertFalse(captured[0].exists())

    @unittest.skipUnless(os.environ.get("NEQSIM_CASE_SCRIPTS"), "requires Java MCP")
    def test_reopen_and_revise(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def cli(*args):
                return subprocess.check_output(
                    [sys.executable, "-PS", self.scripts / "e300_case.py", *args],
                    cwd=root,
                )

            (root / "fluid").write_bytes(self.example.with_suffix(".e300").read_bytes())
            cli("save", self.example, "fluid", "original")
            (root / "fluid").unlink()
            original = (root / "original").read_bytes()
            cli("export", "original", "editable.json")
            edit = json.loads((root / "editable.json").read_bytes())
            self.assertEqual(edit, self.spec)
            edit["process"][5]["isentropicEfficiency"] = 0.81
            (root / "edited").write_text(json.dumps(edit))
            cli("revise", "original", "edited", "variant")
            self.assertEqual(original, (root / "original").read_bytes())
            self.assertEqual(
                json.loads(original)["e300"],
                json.loads((root / "variant").read_bytes())["e300"],
            )
            cli("export", "variant", "edited.xml", "--format", "xml")
            self.assertEqual(
                case.definition(case.parse((root / "edited.xml").read_bytes()), "test"),
                case.definition(edit, "test"),
            )
            powers = []
            for name in ("original", "variant"):
                result = json.loads(json.loads(cli("run", name))["content"][0]["text"])
                self.assertEqual(result["status"], "success")
                self.assertTrue(result["provenance"]["converged"])
                self.assertEqual(unexpected_warnings(result), [])
                report = result["report"]
                self.check_train(report)
                powers.append(report["compressor"]["power"])
            self.assertAlmostEqual(powers[0], 21.259181258433003, places=5)
            self.assertLess(powers[1], powers[0])

    @unittest.skipUnless(
        os.environ.get("NEQSIM_CASE_NATIVE"), "requires the NeqSim wheel"
    )
    def test_native_process_system(self):
        """Build the same train via Java objects without the plugin's model compiler."""
        sim = native_engine(self)
        equipment = sim.process.equipment
        deck = self.example.with_suffix(".e300")
        cmd = [sys.executable, "-PS", self.scripts / "e300_case.py"]
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.check_call(cmd + ["save", self.example, deck, "saved"], cwd=tmp)
            for pressure in (10.0, 12.0):
                with self.subTest(pressure=pressure):
                    fluid = sim.thermo.util.readwrite.EclipseFluidReadWrite.read(
                        str(deck)
                    )
                    fluid.setTemperature(353.15, "K")
                    fluid.setPressure(50.0, "bara")
                    feed = equipment.stream.Stream("feed", fluid)
                    feed.setFlowRate(10000.0, "kg/hr")
                    hp = equipment.separator.Separator("HP", feed)
                    valve = equipment.valve.ThrottlingValve(
                        "valve", hp.getLiquidOutStream()
                    )
                    valve.setOutletPressure(pressure, "bara")
                    heater = equipment.heatexchanger.Heater(
                        "heater", valve.getOutletStream()
                    )
                    heater.setOutTemperature(370.0)
                    lp = equipment.separator.Separator("LP", heater.getOutletStream())
                    compressor = equipment.compressor.Compressor(
                        "compressor", lp.getGasOutStream()
                    )
                    compressor.setOutletPressure(50.0, "bara")
                    compressor.setIsentropicEfficiency(0.75)
                    cooler = equipment.heatexchanger.Cooler(
                        "cooler", compressor.getOutletStream()
                    )
                    cooler.setOutTemperature(310.0)
                    train = sim.process.processmodel.ProcessSystem()
                    for unit in (feed, hp, valve, heater, lp, compressor, cooler):
                        train.add(unit)
                    train.run()

                    project = "saved"
                    if pressure == 12.0:
                        spec = json.loads(
                            self.example.with_suffix(".json").read_bytes()
                        )
                        spec["process"][2]["outletPressure"] = "12 bara"
                        (Path(tmp) / "near.json").write_text(json.dumps(spec))
                        project = "near"
                        subprocess.check_call(
                            cmd + ["revise", "saved", "near.json", project], cwd=tmp
                        )
                    output = subprocess.check_output(cmd + ["run", project], cwd=tmp)
                    result = json.loads(json.loads(output)["content"][0]["text"])
                    self.assertEqual(result["status"], "success")
                    self.assertTrue(result["provenance"]["converged"])
                    report = result["report"]
                    self.assertEqual(
                        report["massBalanceEvidence"]["failedUnitCount"], 0
                    )
                    self.assertAlmostEqual(
                        report["compressor"]["suctionPressure"], pressure
                    )
                    self.assertAlmostEqual(
                        report["compressor"]["massflow"],
                        lp.getGasOutStream().getFlowRate("kg/hr"),
                        delta=1e-5,
                    )
                    self.assertAlmostEqual(
                        report["compressor"]["power"],
                        compressor.getPower("kW"),
                        delta=1e-5,
                    )
                    for key, exchanger in (("heater", heater), ("cooler", cooler)):
                        duty = report[key]["data"]["duty"]
                        self.assertEqual(duty["unit"], "W")
                        self.assertAlmostEqual(
                            float(duty["value"]), exchanger.getDuty(), delta=0.1
                        )

    def check_train(self, report):
        evidence = report["massBalanceEvidence"]
        self.assertEqual(evidence["evaluatedUnitCount"], 7)
        self.assertEqual(evidence["failedUnitCount"], 0)
        self.assertAlmostEqual(report["compressor"]["suctionPressure"], 10)
        self.assertAlmostEqual(report["compressor"]["dischargePressure"], 50)
        self.assertAlmostEqual(
            report["compressor"]["massflow"], 259.376385228, places=5
        )
        self.assertAlmostEqual(
            float(report["cooler"]["data"]["outlet temperature"]["value"]), 36.85
        )

        def condition(stream, key, unit):
            item = stream["conditions"]["overall"][key]
            self.assertEqual(item["unit"], unit)
            return float(item["value"])

        def energy(stream):
            return (
                condition(stream, "mass flow", "kg/hr")
                * condition(stream, "enthalpy", "J/kg")
                / 3600
            )

        def component(stream, name):
            return condition(stream, "molar flow", "mole/hr") * float(
                stream["composition"]["overall"][name]["value"]
            )

        hp, lp = report["HP"], report["LP"]
        products = [hp["gas"], lp["gas"], lp["liquid"]]
        self.assertAlmostEqual(
            sum(condition(s, "mass flow", "kg/hr") for s in products), 10000, places=5
        )
        for name in ("methane", "propane", "PS1", "PS2"):
            total = component(hp["feed"], name)
            self.assertAlmostEqual(
                sum(component(s, name) for s in products), total, delta=total * 1e-7
            )
        duty = report["heater"]["data"]["duty"]
        self.assertEqual(duty["unit"], "W")
        self.assertAlmostEqual(
            sum(map(energy, products)) - energy(hp["feed"]),
            float(duty["value"]),
            delta=0.1,
        )


def native_engine(test):
    from importlib.metadata import distribution

    import jpype

    wheel = distribution("neqsim")
    test.assertEqual(wheel.version, WHEEL_RELEASE)
    jar = wheel.locate_file(f"neqsim/lib/neqsim-{WHEEL_RELEASE}.jar")
    test.assertTrue(jar.is_file())
    if not jpype.isJVMStarted():
        jpype.startJVM(classpath=[str(jar)])
    return jpype.JPackage("neqsim")


class PortableMixer(unittest.TestCase):
    def setUp(self):
        scripts = Path(os.environ.get("NEQSIM_CASE_SCRIPTS", SCRIPTS)).resolve()
        self.cli = [sys.executable, "-PS", scripts / "e300_case.py"]
        refs = scripts.parent / "references"
        self.xml = refs / "e300-mix.xml"
        self.spec = case.parse(self.xml.read_bytes())
        self.gas = refs / "e300-train.e300"
        self.oil = refs / "e300-mix.e300"

    def test_alias_reuse_and_cleanup(self):
        self.assertEqual(
            self.spec, case.parse(self.xml.with_suffix(".json").read_bytes())
        )
        self.assertEqual(self.spec, case.parse(case.export_spec(self.spec, "xml")))
        self.spec["process"].insert(2, dict(self.spec["process"][1], name="east"))
        self.spec["process"][3]["inlets"].append("east")
        oil = self.oil.read_bytes().replace(b"\n", b"\r\n")
        saved = case.pack(self.spec, self.gas.read_bytes(), {"oil": oil})
        paths = []

        def inspect(tool, args):
            self.assertEqual(tool, "runProcess")
            model = args["processJson"]
            self.assertEqual(list(model["fluids"]), ["oil"])
            paths.extend(
                Path(f["e300FilePath"])
                for f in (model["fluid"], model["fluids"]["oil"])
            )
            self.assertEqual(paths[1].read_bytes(), oil)
            self.assertEqual(paths[0].read_bytes(), self.gas.read_bytes())
            for stream in model["process"][1:3]:
                self.assertEqual(stream["fluidRef"], "oil")
            self.assertEqual(model["process"][3]["inlets"], ["north", "south", "east"])

        case.replay(saved, inspect)
        self.assertFalse(any(p.exists() for p in paths))
        saved["fluids"]["oil"]["sha256"] = "bad"
        with self.assertRaisesRegex(ValueError, "checksum"):
            case.replay(saved, self.fail)

    def test_inline_named_fluids_without_paths(self):
        gas = self.gas.read_bytes()
        oil = self.oil.read_bytes()
        saved = case.pack(self.spec, gas, {"oil": oil})

        def inspect(tool, args):
            self.assertEqual(tool, "runProcess")
            model = args["processJson"]
            self.assertEqual(list(model["fluids"]), ["oil"])
            for fluid, raw in (
                (model["fluid"], gas),
                (model["fluids"]["oil"], oil),
            ):
                self.assertNotIn("e300FilePath", fluid)
                self.assertEqual(fluid["e300"]["text"].encode("utf-8"), raw)
                self.assertEqual(
                    fluid["e300"]["sha256"],
                    hashlib.sha256(raw).hexdigest(),
                )
            self.assertEqual(model["process"][1]["fluidRef"], "oil")
            return "ok"

        with mock.patch.object(
            case.tempfile,
            "TemporaryDirectory",
            side_effect=AssertionError("inline replay created a temporary directory"),
        ):
            self.assertEqual(case.replay(saved, inspect, inline=True), "ok")

    def test_duplicate_binding_and_unresolved_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            bind = ["--bind", f"oil={self.oil}"]
            save = [*self.cli, "save", self.xml, self.gas, "saved", *bind]
            duplicate = subprocess.run(
                save + bind, cwd=tmp, check=False, capture_output=True
            )
            self.assertNotEqual(duplicate.returncode, 0)
            self.assertIn(b"unique", duplicate.stderr)
            self.assertFalse((Path(tmp) / "saved").exists())
            subprocess.check_call(save, cwd=tmp)
            saved = (Path(tmp) / "saved").read_bytes()
            self.spec["process"][1]["fluidRef"] = "unbound"
            (Path(tmp) / "edit").write_text(json.dumps(self.spec))
            failure = subprocess.run(
                [*self.cli, "revise", "saved", "edit", "variant"],
                cwd=tmp,
                check=False,
                capture_output=True,
            )
            self.assertNotEqual(failure.returncode, 0)
            self.assertIn(b"unbound", failure.stderr)
            self.assertFalse((Path(tmp) / "variant").exists())
            self.assertEqual((Path(tmp) / "saved").read_bytes(), saved)

    def test_incompatible_fluids_and_invalid_connections(self):
        gas, oil = self.gas.read_bytes(), self.oil.read_bytes()
        for old, new in (
            (b"SRK", b"PR"),
            (b"350.000", b"355.000"),
            (b"0.000000", b"0.000001"),
            (b"0.0100", b"0.0110"),
            (b"0.0100", b"nan"),
            (b"0.0100", b"0.0_100"),
            (b"PS1", b"PS3"),
            (b"BIC\n  0.0000", b"BIC\n  0.0100"),
        ):
            with self.subTest(old=old):
                self.assertIn(old, oil)
                with self.assertRaises(ValueError):
                    case.pack(self.spec, gas, {"oil": oil.replace(old, new, 1)})
        for bindings in ({}, {"extra": oil}, {"oil": oil, "other": gas}):
            with self.assertRaises(ValueError):
                case.pack(self.spec, gas, bindings)
        for inputs in (["north"], ["north", "north"], ["north", "missing"], "a,b"):
            spec = case.parse(self.xml.read_bytes())
            spec["process"][2]["inlets"] = inputs
            with self.assertRaisesRegex(ValueError, "process"):
                case.pack(spec, gas, {"oil": oil})
        self.spec["process"][1]["fluidRef"] = "../path"
        with self.assertRaisesRegex(ValueError, "alias"):
            case.pack(self.spec, gas, {"../path": oil})

    @unittest.skipUnless(
        os.environ.get("NEQSIM_CASE_NATIVE"), "requires the NeqSim wheel"
    )
    def test_native_mixed_feeds(self):
        sim = native_engine(self)
        eq = sim.process.equipment

        def stream(name, deck, temp, flow):
            fluid = sim.thermo.util.readwrite.EclipseFluidReadWrite.read(str(deck))
            fluid.setTemperature(temp, "K")
            fluid.setPressure(50.0, "bara")
            feed = eq.stream.Stream(name, fluid)
            feed.setFlowRate(flow, "kg/hr")
            return feed

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def cli(*args):
                return subprocess.check_output(self.cli + list(args), cwd=root)

            (root / "gas").write_bytes(self.gas.read_bytes())
            (root / "oil").write_bytes(self.oil.read_bytes())
            cli("save", self.xml, "gas", "base", "--bind", "oil=oil")
            (root / "gas").unlink()
            (root / "oil").unlink()
            cli("export", "base", "edit")
            edited = json.loads((root / "edit").read_bytes())
            self.assertEqual(edited, self.spec)
            edited["process"][1]["flowRate"] = "2000 kg/hr"
            (root / "variant").write_text(json.dumps(edited))
            cli("revise", "base", "variant", "low")
            for project, rate in (("base", 4000.0), ("low", 2000.0)):
                with self.subTest(project=project):
                    north = stream("north", self.gas, 353.15, 6000.0)
                    south = stream("south", self.oil, 313.15, rate)
                    mixer = eq.mixer.Mixer("mix")
                    mixer.addStream(north)
                    mixer.addStream(south)
                    sep = eq.separator.Separator("HP", mixer.getOutletStream())
                    train = sim.process.processmodel.ProcessSystem()
                    for unit in (north, south, mixer, sep):
                        train.add(unit)
                    train.run()
                    result = json.loads(
                        json.loads(cli("run", project))["content"][0]["text"]
                    )
                    self.assertEqual(result["status"], "success")
                    self.assertTrue(result["provenance"]["converged"])
                    self.assertEqual(unexpected_warnings(result), [])
                    report = result["report"]
                    self.assertEqual(
                        report["massBalanceEvidence"]["failedUnitCount"], 0
                    )
                    temp = float(report["mix"]["data"]["outlet temperature"]["value"])
                    self.assertAlmostEqual(
                        temp, mixer.getOutletStream().getTemperature("C"), delta=1e-6
                    )
                    self.assertTrue(40 < temp < 80)
                    self.check_balance(report, rate, sep)

    def check_balance(self, report, rate, sep):
        def value(s, key, unit):
            item = s["conditions"]["overall"][key]
            self.assertEqual(item["unit"], unit)
            return float(item["value"])

        def mass(s):
            return value(s, "mass flow", "kg/hr")

        def fraction(s, name):
            return float(s["composition"]["overall"][name]["value"])

        def energy(s):
            return mass(s) * value(s, "enthalpy", "J/kg") / 3600

        feeds = [report["north"], report["south"]]
        products = [report["HP"]["gas"], report["HP"]["liquid"]]
        self.assertAlmostEqual(fraction(feeds[0], "methane"), 0.70)
        self.assertAlmostEqual(fraction(feeds[1], "methane"), 0.01)
        self.assertAlmostEqual(mass(feeds[1]), rate)
        self.assertAlmostEqual(
            mass(products[0]), sep.getGasOutStream().getFlowRate("kg/hr"), delta=1e-5
        )
        self.assertAlmostEqual(sum(map(mass, products)), 6000 + rate, delta=1e-5)
        self.assertAlmostEqual(
            sum(map(energy, feeds)), sum(map(energy, products)), delta=0.1
        )
        for name in ("methane", "propane", "PS1", "PS2"):

            def component(streams, component_name):
                return sum(
                    fraction(s, component_name) * value(s, "molar flow", "mole/hr")
                    for s in streams
                )

            total = component(feeds, name)
            self.assertAlmostEqual(total, component(products, name), delta=total * 1e-7)


class QualificationWorkflow(unittest.TestCase):
    def test_default_branch_and_manual_triggers(self):
        workflows = (
            ROOT / ".github/workflows/e300-inline.yml",
            ROOT / ".github/workflows/e300-inline-java.yml",
        )
        for workflow in workflows:
            text = workflow.read_text(encoding="utf-8")
            with self.subTest(workflow=workflow.name):
                self.assertIn("  push:\n    branches: [main]\n", text)
                self.assertIn("  workflow_dispatch:\n", text)

        java = workflows[1].read_text(encoding="utf-8")
        for evidence_field in (
            '"pluginCommit": plugin_commit',
            '"workflowEvent": os.environ["GITHUB_EVENT_NAME"]',
            '"workflowRef": os.environ["GITHUB_REF"]',
            '"workflowRunId": os.environ["GITHUB_RUN_ID"]',
        ):
            self.assertIn(evidence_field, java)
        self.assertIn(
            "name: neqsim-mcp-runner-c8fc8749-inline-e300-${{ github.sha }}",
            java,
        )


if __name__ == "__main__":
    unittest.main()
