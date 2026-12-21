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

The demo took about 17 minutes here, with other jobs running on the same machine. Most of the time went to one case of the small-trunk concept (about 8 minutes). A production-only variant with two concepts and one case took about 10 minutes, and a satellite tie-in with two concepts and two cases took 10 to 12 minutes (about 2 minutes for a plateau case and 4 for a late-life case). Solved cases are cached under `<out>/cache`, so a rerun after a change that does not touch a service reuses its results.

The specification holds the fluid compositions, the well data and the layout coordinates. Keep it and the output in approved storage, like a process file. When reporting a problem upstream, reproduce it from the public demo case and do not include a project layout, figure or well names.

## What was tested (NeqSim 3.32.0, `devtools` at `1c7032b`)

| Case | Result |
| --- | --- |
| Public demo (`--demo`): four producers on two templates, two water injectors, trunk line, riser, umbilical, three concepts, three cases | Ran end to end. 15 drawing sheets, Word report, validation 31 checks with 0 failed and 11 warnings, readiness `SCREENING` |
| The demo changed to production only: no template structures (`structures: []`), no injection service, other ids for the host, riser base, manifolds and lines, two concepts, one case. Started from a sparse checkout with `pom.xml` present | Ran end to end. 12 drawing sheets, Word report, validation 31 checks with 0 failed and 11 warnings. The field plan draws the wells as satellites |
| The demo with methane as `fluids.injection_water` | Stopped by the specification check before any model was built: "Injection requires liquid water in fluids.injection_water. Gas injection is unsupported by surf_study.v1" |
| The demo cut to one concept | Stopped by the specification check: at least two concepts are required |
| Satellite tie-in, production only: four producers, each on its own small structure; a ring between three of them (concept A) and the same layout without the ring line (concept B); a double flowline from one well; two loops of two parallel lines each to a riser base; one riser to the host; an umbilical; plateau and late-life cases. The specification check gave no findings | The solve ran for both concepts and cases. All four solves converged and every acceptance criterion passed (the smallest hydrate margin was 5.3 K in late life against a 3 K limit). The well rates added up to the host inlet rate (48.3 kg/s at plateau). The parallel lines shared the flow (5.84 and 5.83 kg/s in the double flowline). The ring line carried about 4 kg/s and changed the host rate by less than 0.2 %. 13 drawing sheets and a Word report were written. Validation: 31 checks, 1 failed (the automated layout check on 2 sheets, see the gaps), 8 warnings, readiness `NOT_READY` |

Tested on 3.31.0 with `devtools` at `d9957c3` and not repeated:

| Case | Result |
| --- | --- |
| The satellite tie-in above with a gas injection well fed from the host through a riser and a flowline | Not solved by the toolkit. The library solved it when the well used the squared-pressure gas law `WellFlow.addInjectionZone`: converged in 7 coupling iterations with both Darcy-Weisbach and Beggs and Brill lines. This was a test edit of a copy of the toolkit, not a supported route |

All inputs were invented or assumed. These runs show that the model builds and converges. They say nothing about a real field. The umbilical, cooldown and cost results were calculated but not reviewed. The cost total is a screening default and not a basis for a decision.

### Input hints from the satellite run

- Give parallel lines different route points. With the same points their labels sit on top of each other on the field plan.
- Keep ids short and give each line a tag that differs from its id. The labels print both (for example `FL-201 (LW1)`), and the asset list on the installation sheet fell below the minimum text height (1.9 mm against 2.2 mm) when it held 14 long ids.
- Always give an `umbilical` block, and add `spare` to it, even as text saying that it is to be defined. Without the block the run stops at once, and without `spare` the report step stops (see the gaps).
- Look at every sheet. The automated check found some label overlaps but not the lines that cross labels on the network schematic and the field plan.

## Known gaps (candidates for upstream)

Say these to the user before starting a study of this kind. Do not write plugin code around them. The 3.31.0 findings were reported in [NeqSim-Colab #450](https://github.com/EvenSol/NeqSim-Colab/issues/450), and NeqSim 3.32.0 answers most of them.

- **Injection wells are liquid water only.** Gas injection and gas lift lines cannot be studied with the toolkit. In 3.32.0 the specification check says so before the solve. The library has the gas well law, a compressor edge and a choke edge.
- **The automatic layout of the network schematic and the process-flow sheet can fail its own check.** For the satellite tie-in one loop line label overlapped a tie-in label on both sheets, which fails `V-DWG-LAYOUT` and sets readiness to `NOT_READY` although every calculation check passes. Renaming a node did not move it. These sheets are laid out by the toolkit, so the fix belongs upstream. Say which sheets fail and that the results are not affected. Do not edit a drawing by hand.
- **A missing `umbilical.spare` stops the report step.** The specification check gives no finding, and the report builder fails with `KeyError: 'spare'` after all cases are solved and the drawings are made. A rerun with the field added reuses the cached solves. Reproduced on the demo.
- **A study without an `umbilical` block stops at once with `KeyError: 'umbilical'`.** The specification check only warns that no umbilical is specified. Until this is fixed, give a minimal umbilical block. Reproduced on the demo.

The three findings above were reported with reproductions in [NeqSim-Colab #527](https://github.com/EvenSol/NeqSim-Colab/issues/527).
- **Solve time.** One case of the small-trunk concept took about 8 minutes, against about 1 minute for the others. Tell the user that a study with several concepts and cases can take tens of minutes.

Fixed in 3.32.0 (seen in the runs above): the specification check now refuses a gas in `injection_water`; drawings and the report follow the supplied layout and no longer need the demo's node names, a template structure or an injection service; the toolkit starts from a sparse checkout with `pom.xml` present; and the dataset records the engine as `neqsim-3.32.0.jar` in place of `workspace classes`.

## Not tested

- Wells with tubing (`well.tubing`, vertical lift) and oil wells with a linear productivity index.
- Water injection on a layout other than the demo.
- A ring or parallel lines together with an injection service. The satellite run had no injection service.
- The umbilical, cooldown, DNV-ST-F101 and cost results on a layout other than the demo. They were calculated but not reviewed.
- The Word to PDF export (`--no-word` was used) and the `--strict` mode.
- Well paths below the tree and reservoir segments. These are outside the SURF toolkit.
