"""Run a methane–water TP flash in the current Python process with NeqSim's JVM."""

from functools import lru_cache
import hashlib
from importlib.metadata import PackageNotFoundError, version
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp_session import WHEEL_RELEASE, load_record

# Java library in the published neqsim 3.32.0 Python wheel, distinct from the MCP runner.
# It is the neqsim-3.32.0.jar asset of the NeqSim release.
WHEEL_JAR_SHA256 = "2c81591cf332bafdd21459e2398699986467769e398623d8b005273fd41de29c"
PRESSURE_BARA = 40.0
FEED = {"methane": 0.9, "water": 0.1}


def lab_temperature(arguments):
    """Match the actual direct calculation, independently of editable example files."""
    t = arguments.get("temperature")
    feed = arguments.get("components")
    if isinstance(feed, str):
        feed = load_record(feed)
    expected = {
        "components": FEED,
        "temperature": t,
        "temperatureUnit": "K",
        "pressure": PRESSURE_BARA,
        "pressureUnit": "bara",
        "eos": "CPA",
        "flashType": "TP",
    }
    if (
        type(t) not in (int, float)
        or not 293.15 <= t <= 303.15
        or {**arguments, "components": feed} != expected
    ):
        raise ValueError("Expected the public CPA lab at 40 bara and 20–30 °C")
    return t


def class_jar(java_class, paths):
    """Resolve the actual class origin, including JPype's dynamic class loader."""
    source = java_class.getProtectionDomain().getCodeSource()
    url = source.getLocation() if source is not None else None
    if url is None:
        resource = java_class.getResource(str(java_class.getSimpleName()) + ".class")
        if resource is None or resource.getProtocol() != "jar":
            raise ValueError("Cannot verify the loaded NeqSim class origin")
        url = resource.openConnection().getJarFileURL()
    if url.getProtocol() != "file":
        raise ValueError("Expected a local NeqSim JAR")
    return Path(str(paths.get(url.toURI()))).resolve(strict=True)


@lru_cache(maxsize=1)
def verified_engine():
    """Check both classes once per JVM before the first direct flash."""
    try:
        installed = version("neqsim")
    except PackageNotFoundError as exc:
        raise ImportError(
            f"the neqsim wheel is not installed. Run: pip install neqsim=={WHEEL_RELEASE}"
        ) from exc
    if installed != WHEEL_RELEASE:
        raise ValueError(
            f"Expected the pinned neqsim {WHEEL_RELEASE} wheel, found {installed}. "
            f"Run: pip install neqsim=={WHEEL_RELEASE}"
        )
    from neqsim import jneqsim, jpype

    paths = jpype.JClass("java.nio.file.Paths")
    origins = {
        class_jar(cls.class_, paths)
        for cls in (
            jneqsim.thermo.system.SystemSrkCPAstatoil,
            jneqsim.thermodynamicoperations.ThermodynamicOperations,
        )
    }
    if len(origins) != 1:
        raise ValueError("NeqSim model and flash classes came from different JARs")
    with origins.pop().open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != WHEEL_JAR_SHA256:
        raise ValueError(
            "Loaded NeqSim JAR differs from the pinned wheel. Use a fresh Python process."
        )
    return jneqsim


def methane_water_flash(temperature_k=293.15):
    jneqsim = verified_engine()
    pressure_bara = PRESSURE_BARA
    feed = FEED.copy()
    mixture = jneqsim.thermo.system.SystemSrkCPAstatoil(temperature_k, pressure_bara)
    for component, amount in feed.items():
        mixture.addComponent(component, amount)
    mixture.setMixingRule(10)
    mixture.setMultiPhaseCheck(True)
    jneqsim.thermodynamicoperations.ThermodynamicOperations(mixture).TPflash()
    mixture.init(1)

    phases = []
    for index in range(mixture.getNumberOfPhases()):
        phase = mixture.getPhase(index)
        phases.append(
            {
                "phase": str(phase.getPhaseTypeName()),
                "mole_fraction": phase.getBeta(),
                "composition": {name: phase.getComponent(name).getx() for name in feed},
                "fugacity_coefficients": {
                    name: phase.getComponent(name).getFugacityCoefficient()
                    for name in feed
                },
            }
        )

    def within(value, expected):
        return math.isclose(value, expected, rel_tol=0, abs_tol=1e-8)

    for phase in phases:
        values = [phase["mole_fraction"], *phase["composition"].values()]
        if not all(0 <= value <= 1 for value in values):
            raise ValueError("Invalid phase fraction or composition")
        if not within(sum(phase["composition"].values()), 1):
            raise ValueError("Phase composition does not sum to one")
    if not within(sum(p["mole_fraction"] for p in phases), 1):
        raise ValueError("Phase fractions do not sum to one")
    for name, amount in feed.items():
        recovered = sum(p["mole_fraction"] * p["composition"][name] for p in phases)
        if not within(recovered, amount):
            raise ValueError(f"Component balance failed for {name}")
    return {
        "neqsim_python_version": WHEEL_RELEASE,
        "loaded_runtime_sha256": WHEEL_JAR_SHA256,
        "eos": "SRK-CPA (Statoil)",
        "mixing_rule": 10,
        "temperature_K": temperature_k,
        "pressure_bara": pressure_bara,
        "feed_mole_fraction": feed,
        "phases": phases,
    }


if __name__ == "__main__":
    try:
        print(json.dumps(methane_water_flash(), indent=2, allow_nan=False))
    except (ImportError, ValueError) as exc:
        sys.exit(f"Direct flash not run: {exc}")
