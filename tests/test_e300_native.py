"""Round-trip a portable E300 case through the real runProcess JSON shape."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(
    os.environ.get(
        "NEQSIM_CASE_SCRIPTS",
        Path(__file__).resolve().parents[1] / "plugins/neqsim/skills/neqsim/scripts",
    )
).resolve()
REFS = SCRIPTS.parent / "references"
sys.path.insert(0, str(SCRIPTS))
import e300_case as case
from mcp_session import WHEEL_RELEASE


def native_reference():
    """Run inside a moved project so Java resolves the relative decks itself."""
    from importlib.metadata import distribution

    import jpype

    wheel = distribution("neqsim")
    if wheel.version != WHEEL_RELEASE:
        raise ValueError("Use the pinned NeqSim wheel")
    jar = wheel.locate_file(f"neqsim/lib/neqsim-{WHEEL_RELEASE}.jar")
    jpype.startJVM(classpath=[str(jar)])
    sim = jpype.JPackage("neqsim")
    source = Path("process.json").read_text(encoding="utf-8")
    result = sim.process.processmodel.ProcessSystem.fromJsonAndRun(source)
    if not result.isSuccess():
        raise RuntimeError(str(result.getErrors()))
    system = result.getProcessSystem()

    def run(model):
        response = json.loads(str(sim.mcp.runners.ProcessRunner.run(json.dumps(model))))
        if (
            response["status"] != "success"
            or not response["provenance"]["converged"]
            or response.get("warnings")
        ):
            raise RuntimeError("Native process did not converge cleanly")
        return response["report"]

    before = run(json.loads(source))
    hp = system.getUnit("HP")
    gas = hp.getGasOutStream().getFlowRate("kg/hr")
    liquid = hp.getLiquidOutStream().getFlowRate("kg/hr")

    after = case.replay(
        case.load_record(Path("repacked").read_text()),
        lambda tool, args: run(args["processJson"]),
    )
    if before != after:
        raise AssertionError("Repacked model changed the process report")
    Path("evidence.json").write_text(
        json.dumps([gas, liquid, after["massBalanceEvidence"]["failedUnitCount"]])
    )


class NativeExchange(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.gas = REFS / "e300-train.e300"
        self.oil = REFS / "e300-mix.e300"
        self.model = case.parse((REFS / "e300-native.json").read_bytes())

    def cli(self, *args, cwd=None):
        subprocess.run(
            [sys.executable, "-PS", SCRIPTS / "e300_case.py", *args],
            cwd=cwd or self.root,
            check=True,
        )

    def test_canonical_examples(self):
        for spec in (
            {"temperature": "80 C", "pressure": "50 bara"},
            {
                "temperature": "80 C",
                "pressure": "50 bara",
                "flowRate": "6000 kg/h",
                "separator": "HP",
            },
            case.parse((REFS / "e300-train.xml").read_bytes()),
            case.parse((REFS / "e300-mix.xml").read_bytes()),
        ):
            named = (
                {"oil": self.oil.name}
                if any("fluidRef" in unit for unit in spec.get("process", []))
                else {}
            )
            model = case.definition(spec, self.gas.name, named)
            if named:
                self.assertEqual(model, self.model)
            compact = case.native_spec(model, self.gas.name, named)
            for fmt in ("xml", "json"):
                decoded = case.parse(case.export_spec(compact, fmt))
                self.assertEqual(model, case.definition(decoded, self.gas.name, named))

    def test_no_lossy_fallback(self):
        for path, value in (
            (("autoRun",), False),
            (("fluid", "model"), "PR"),
            (("fluid", "e300FilePath"), "../e300-train.e300"),
            (("fluid", "pressure"), True),
            (("fluid", "temperature"), float("inf")),
            (("fluids", "oil", "pressure"), 40.0),
            (("fluids", "oil", "e300FilePath"), self.gas.name),
            (("process", 0, "properties", "flowRate"), [True, "kg/hr"]),
            (("process", 0, "properties", "flowRate"), [1, "Sm3/hr"]),
            (("process", 0, "properties", "composition"), {"methane": 1}),
            (("process", 1, "properties", "temperature"), [40, "C"]),
            (("process", 1, "fluidRef"), "missing"),
            (("process", 2, "inlets"), ["north", "north"]),
            (("process", 2, "properties"), {"type": "Separator"}),
            (("process", 3, "controller"), "missing"),
        ):
            model = json.loads(json.dumps(self.model))
            obj = model
            for key in path[:-1]:
                obj = obj[key]
            obj[path[-1]] = value
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                case.native_spec(model, self.gas.name, {"oil": self.oil.name})
        with self.assertRaises(ValueError):
            case.native_spec(self.model, self.gas.name, {})

    def test_native_to_compact_and_revise(self):
        self.cli(
            "save",
            REFS / "e300-native.json",
            self.gas,
            "saved",
            "--bind",
            f"oil={self.oil}",
        )
        original = (self.root / "saved").read_bytes()
        self.cli("export", "saved", "spec.xml", "--format", "xml")
        self.cli("unpack", "saved", "workspace")
        folder = self.root / "workspace"
        self.assertEqual(self.gas.read_bytes(), (folder / "default.e300").read_bytes())
        self.assertEqual(
            self.oil.read_bytes(), (folder / "fluid-oil.e300").read_bytes()
        )
        native = json.loads((folder / "process.json").read_bytes())
        compact = case.parse((self.root / "spec.xml").read_bytes())
        self.assertEqual(
            native, case.definition(compact, "default.e300", {"oil": "fluid-oil.e300"})
        )
        native["process"][1]["properties"]["flowRate"][0] = 2000
        (folder / "process.json").write_text(json.dumps(native))
        shutil.copyfile(folder / "process.json", self.root / "revision.json")
        shutil.rmtree(folder)
        self.cli("revise", "saved", "revision.json", "variant")
        self.cli("unpack", "variant", "new")
        self.assertEqual(
            json.loads((self.root / "new/process.json").read_bytes()), native
        )
        self.assertEqual((self.root / "saved").read_bytes(), original)

    def test_no_overwrite_or_damaged_asset(self):
        spec = case.parse((REFS / "e300-mix.xml").read_bytes())
        record = case.pack(spec, self.gas.read_bytes(), {"oil": self.oil.read_bytes()})
        with self.assertRaises(FileExistsError):
            case.unpack(record, self.root)
        record["fluids"]["oil"]["sha256"] = "corrupt"
        with self.assertRaises(ValueError):
            case.unpack(record, self.root / "damaged")
        self.assertFalse((self.root / "damaged").exists())

    @unittest.skipUnless(
        os.environ.get("NEQSIM_CASE_NATIVE"), "requires pinned Java wheel"
    )
    def test_moved_directory_and_fresh_replay(self):
        for name, gas_flow in (("train", 2484.17021367), ("mix", 1326.37261170)):
            with self.subTest(case=name):
                extra = ["--bind", f"oil={self.oil}"] if name == "mix" else []
                self.cli("save", REFS / f"e300-{name}.xml", self.gas, name, *extra)
                self.cli("unpack", name, "work")
                moved = self.root / f"moved {name}"
                (self.root / "work").rename(moved)
                extra = ["--bind", "oil=fluid-oil.e300"] if name == "mix" else []
                self.cli(
                    "save",
                    "process.json",
                    "default.e300",
                    "repacked",
                    *extra,
                    cwd=moved,
                )
                subprocess.run(
                    [sys.executable, Path(__file__).resolve(), "--native-reference"],
                    cwd=moved,
                    check=True,
                )
                gas, liquid, failed = json.loads((moved / "evidence.json").read_bytes())
                self.assertEqual(failed, 0)
                self.assertAlmostEqual(gas, gas_flow, delta=1e-5)
                self.assertAlmostEqual(gas + liquid, 10000, delta=1e-5)
                if os.environ.get("NEQSIM_CASE_STDIO"):
                    packed = self.root / f"{name}.case"
                    (moved / "repacked").rename(packed)
                    shutil.rmtree(moved)
                    output = subprocess.check_output(
                        [
                            sys.executable,
                            "-PS",
                            SCRIPTS / "e300_case.py",
                            "run",
                            packed,
                        ],
                        cwd=self.root,
                    )
                    result = json.loads(json.loads(output)["content"][0]["text"])
                    self.assertEqual(result["status"], "success")
                    self.assertTrue(result["provenance"]["converged"])
                    # The case gives no equipment sizes, and the server may say so.
                    unexpected = [
                        w
                        for w in result.get("warnings") or []
                        if not w.startswith("EQUIPMENT_NOT_SIZED:")
                    ]
                    self.assertEqual(unexpected, [])
                    flow = result["report"]["HP"]["gas"]["conditions"]["overall"][
                        "mass flow"
                    ]
                    self.assertEqual(flow["unit"], "kg/hr")
                    self.assertAlmostEqual(float(flow["value"]), gas, delta=1e-5)


if __name__ == "__main__":
    if sys.argv[1:] == ["--native-reference"]:
        native_reference()
    else:
        unittest.main()
