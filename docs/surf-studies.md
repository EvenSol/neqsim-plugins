# Subsea network (SURF) studies

A subsea production system (wells, jumpers, flowlines, loops, risers, injection lines and an umbilical tied back to a host) is modelled by **NeqSim**, and the study workflow is NeqSim's own `surf-design-study` agent. The plugin adds nothing to the calculation. This page records how to run it inside a session and what we saw on NeqSim 3.31.0.

## What NeqSim provides

| Layer | Where | Use it for |
| --- | --- | --- |
| Library | `FieldNetworkTopology` over `LoopedPipeNetwork`, live `WellFlow` wells bound with `FieldWellNetworkCoupler`, `SubseaProductionSystem` | Solving the pressure and flow of a looped multiphase network with wells as boundaries |
| Toolkit | `neqsim surf-study` in `devtools` (pinned revision `d9957c3`) | One specification file (`surf_study.v1`) to a generated model, solved cases, checks, drawings and a report |
| Workflow | Core agent `surf-design-study` with `neqsim-surf-design-study`, `neqsim-surf-model-generation` and `neqsim-surf-report-drawings` | The steps, gates and wording for a reviewable study |

Find the pinned links with `python scripts/catalog.py surf` and `python scripts/catalog.py subsea`.

No MCP tool runs a SURF network in 3.31.0. `runCapability` with a search for the subsea classes returns them as `inspection-only`. Use local Python/JPype with the toolkit, or the Java API.

## Running the toolkit in a session

Fetch `devtools` and install the packages as described for the process report in [process-models.md](process-models.md#reports). Then:

```sh
# the sparse checkout also brings the root pom.xml; with it the toolkit tries to build NeqSim with Maven and stops
rm pom.xml

PYTHONPATH=devtools python devtools/neqsim_cli.py surf-study --demo --out demo --no-word
PYTHONPATH=devtools python devtools/neqsim_cli.py surf-study --init study_inputs
PYTHONPATH=devtools python devtools/neqsim_cli.py surf-study study.yaml --out surf_report --no-word
```

Removing `pom.xml` (or copying `devtools` to a folder with no `pom.xml` above it) makes the toolkit start the JVM on the installed `neqsim==3.31.0` library. This is a temporary step for the gap described below. Drop it when the toolkit falls back to the installed library by itself.

The demo took about 10 minutes here. A specification with 14 production lines took about 15 minutes for two concepts and two cases. Solved cases are cached under `<out>/cache`, so a rerun after a change that does not touch a service reuses its results.

The specification holds the fluid compositions, the well data and the layout coordinates. Keep it and the output in approved storage, like a process file. When reporting a problem upstream, reproduce it from the public demo case and do not include a project layout, figure or well names.

## What was tested (NeqSim 3.31.0, `devtools` at `d9957c3`)

| Case | Result |
| --- | --- |
| Public demo (`--demo`): four producers on two templates, two water injectors, trunk line, riser, umbilical, three concepts, three cases | Ran end to end. 15 drawing sheets, Word report, validation 31 checks with 0 failed and 11 warnings, readiness `SCREENING` |
| Synthetic satellite tie-in: four producers each on its own structure, a ring between three of them, a double flowline from the fourth, two loops of two parallel lines each to a riser base, one riser to the host | The specification check gave no findings. The production network converged for two concepts and two cases. Mass balance closed (sum of the well rates equal to the host inlet rate) and the parallel lines shared the flow as expected |
| The same case with a gas injection well fed from the host through a riser and a flowline | Not solved by the toolkit (see gaps). The library solved it when the well used the squared-pressure gas law `WellFlow.addInjectionZone`: converged in 7 coupling iterations with both Darcy-Weisbach and Beggs and Brill lines. This was a test edit of a copy of the toolkit, not a supported route |

All inputs were invented. These runs show that the model builds and converges. They say nothing about a real field.

## Known gaps (candidates for upstream)

Until these are fixed in NeqSim, say them to the user before starting a study of this kind. Do not write plugin code around them. They are reported in [NeqSim-Colab #450](https://github.com/EvenSol/NeqSim-Colab/issues/450) (filed there because `equinor/neqsim` was not reachable; move it when access is available).

- **Injection wells are liquid only.** The toolkit takes the injection fluid from the fixed id `injection_water` and binds injectors with `WellFlow.addLiquidInjectionZone`, which needs a single liquid phase. With a gas the injection service ends with `converged False` after 60 coupling iterations. Gas injection and gas lift lines cannot be studied with the toolkit. The library has the gas well law, a compressor edge and a choke edge.
- **The specification check accepts what later stages cannot handle.** A gas in `injection_water`, wells without a template structure, and a study without an injection service all pass the check and fail after the cases are solved.
- **Drawings and report assume the demo layout.** The field plan needs at least one node with a `structure`. The network schematic needs an injection service and a node named `INJ-SRC`. Hand checks, the installation sequence and report text look up `HOST-IN`, `INJ-PUMP`, `RI-INJ`, `IFL-1`, `T1`, `T2`, `FL-TRUNK`, `RI-1`, `FL-T2` and `FL-T2D` by name. For another layout, expect the solved dataset (`<out>/dataset/surf_study.json`) and no drawing set or report. Give the user tables from the dataset and say that the drawings are not available.
- **Satellite wells on the field plan.** With one small structure per well the plan is drawn but labels overlap and the sheet fails its own layout check.
- **Start-up from a sparse checkout.** With `pom.xml` present and no built classes the toolkit runs Maven and stops (see above).
- **Engine label.** The dataset records `neqsim_version: workspace classes` when it runs on the installed 3.31.0 library. State the engine version yourself.

## Not tested

- Wells with tubing (`well.tubing`, vertical lift) and oil wells with a linear productivity index.
- Water injection on a layout other than the demo.
- The umbilical, cooldown, DNV-ST-F101 and cost results on a layout other than the demo. They were calculated but not reviewed.
- The Word to PDF export (`--no-word` was used) and the `--strict` mode.
- Well paths below the tree and reservoir segments. These are outside the SURF toolkit.
