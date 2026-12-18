# Subsea network (SURF) studies

A subsea production system (wells, jumpers, flowlines, loops, risers, injection lines and an umbilical tied back to a host) is modelled by **NeqSim**, and the study workflow is NeqSim's own `surf-design-study` agent. The plugin adds nothing to the calculation. This page records how to run it inside a session and what we saw on NeqSim 3.32.0. Results from 3.31.0 that were not repeated are marked.

## What NeqSim provides

| Layer | Where | Use it for |
| --- | --- | --- |
| Library | `FieldNetworkTopology` over `LoopedPipeNetwork`, live `WellFlow` wells bound with `FieldWellNetworkCoupler`, `SubseaProductionSystem` | Solving the pressure and flow of a looped multiphase network with wells as boundaries |
| Toolkit | `neqsim surf-study` in `devtools` (pinned revision `1c7032b`) | One specification file (`surf_study.v1`) to a generated model, solved cases, checks, drawings and a report |
| Workflow | Core agent `surf-design-study` with `neqsim-surf-design-study`, `neqsim-surf-model-generation` and `neqsim-surf-report-drawings` | The steps, gates and wording for a reviewable study |

Find the pinned links with `python scripts/catalog.py surf` and `python scripts/catalog.py subsea`.

No MCP tool in the 3.32.0 list runs a `surf_study.v1` specification. New in 3.32.0, `runProcess` accepts a small network definition (`fluid`, `nodes` and `elements`; see `getExample` with category `well-network` and name `two-wells`). That example converged here with a warning that the calculation is isothermal with one fluid. It is a pressure and flow check, not a SURF study, and nothing else was tested with it. A `runCapability` search lists the subsea classes. Whether one can be invoked was not tested. Use local Python/JPype with the toolkit, or the Java API.

## Running the toolkit in a session

Fetch `devtools` and install the packages as described for the process report in [process-models.md](process-models.md#reports). Then:

```sh
PYTHONPATH=devtools python devtools/neqsim_cli.py surf-study --demo --out demo --no-word
PYTHONPATH=devtools python devtools/neqsim_cli.py surf-study --init study_inputs
PYTHONPATH=devtools python devtools/neqsim_cli.py surf-study study.yaml --out surf_report --no-word
```

The sparse checkout also brings the root `pom.xml`. With the pinned `devtools` the toolkit still starts on the installed `neqsim==3.32.0` library, so the file can stay. (With the 3.31.0 `devtools` it had to be removed.)

The demo took about 17 minutes here, with other jobs running on the same machine. Most of the time went to one case of the small-trunk concept (about 8 minutes). A production-only variant with two concepts and one case took about 10 minutes. Solved cases are cached under `<out>/cache`, so a rerun after a change that does not touch a service reuses its results.

The specification holds the fluid compositions, the well data and the layout coordinates. Keep it and the output in approved storage, like a process file. When reporting a problem upstream, reproduce it from the public demo case and do not include a project layout, figure or well names.

## What was tested (NeqSim 3.32.0, `devtools` at `1c7032b`)

| Case | Result |
| --- | --- |
| Public demo (`--demo`): four producers on two templates, two water injectors, trunk line, riser, umbilical, three concepts, three cases | Ran end to end. 15 drawing sheets, Word report, validation 31 checks with 0 failed and 11 warnings, readiness `SCREENING` |
| The demo changed to production only: no template structures (`structures: []`), no injection service, other ids for the host, riser base, manifolds and lines, two concepts, one case. Started from a sparse checkout with `pom.xml` present | Ran end to end. 12 drawing sheets, Word report, validation 31 checks with 0 failed and 11 warnings. The field plan draws the wells as satellites |
| The demo with methane as `fluids.injection_water` | Stopped by the specification check before any model was built: "Injection requires liquid water in fluids.injection_water. Gas injection is unsupported by surf_study.v1" |
| The demo cut to one concept | Stopped by the specification check: at least two concepts are required |

Tested on 3.31.0 with `devtools` at `d9957c3` and not repeated:

| Case | Result |
| --- | --- |
| Synthetic satellite tie-in: four producers each on its own structure, a ring between three of them, a double flowline from the fourth, two loops of two parallel lines each to a riser base, one riser to the host | The production network converged for two concepts and two cases. Mass balance closed (sum of the well rates equal to the host inlet rate) and the parallel lines shared the flow as expected |
| The same case with a gas injection well fed from the host through a riser and a flowline | Not solved by the toolkit. The library solved it when the well used the squared-pressure gas law `WellFlow.addInjectionZone`: converged in 7 coupling iterations with both Darcy-Weisbach and Beggs and Brill lines. This was a test edit of a copy of the toolkit, not a supported route |

All inputs were invented. These runs show that the model builds and converges. They say nothing about a real field.

## Known gaps (candidates for upstream)

Say these to the user before starting a study of this kind. Do not write plugin code around them. The 3.31.0 findings were reported in [NeqSim-Colab #450](https://github.com/EvenSol/NeqSim-Colab/issues/450), and NeqSim 3.32.0 answers most of them.

- **Injection wells are liquid water only.** Gas injection and gas lift lines cannot be studied with the toolkit. In 3.32.0 the specification check says so before the solve. The library has the gas well law, a compressor edge and a choke edge.
- **A ring or parallel lines were not tested on 3.32.0.** The layouts above are trees. The upstream change mentions ring routes, but we did not run one.
- **Solve time.** One case of the small-trunk concept took about 8 minutes, against about 1 minute for the others. Tell the user that a study with several concepts and cases can take tens of minutes.

Fixed in 3.32.0 (seen in the runs above): the specification check now refuses a gas in `injection_water`; drawings and the report follow the supplied layout and no longer need the demo's node names, a template structure or an injection service; the toolkit starts from a sparse checkout with `pom.xml` present; and the dataset records the engine as `neqsim-3.32.0.jar` in place of `workspace classes`.

## Not tested

- Wells with tubing (`well.tubing`, vertical lift) and oil wells with a linear productivity index.
- Water injection on a layout other than the demo, and a layout with a ring or parallel lines on 3.32.0.
- A layout with one small structure per well. On 3.31.0 its field plan labels overlapped and the sheet failed its own layout check.
- The umbilical, cooldown, DNV-ST-F101 and cost results on a layout other than the demo. They were calculated but not reviewed.
- The Word to PDF export (`--no-word` was used) and the `--strict` mode.
- Well paths below the tree and reservoir segments. These are outside the SURF toolkit.
