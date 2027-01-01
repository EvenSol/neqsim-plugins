<p align="center">
  <img src="./assets/neqsim-logo.png" alt="NeqSim" width="120">
</p>

# NeqSim plugin user manual

This manual is for people who use the plugin by talking to an assistant (Claude, ChatGPT, Copilot or Codex). You do not run commands yourself. The manual shows what to ask and distinguishes the original NeqSim 3.32.0 examples from the calculation gallery replayed on an earlier MCP runner. Numbers and figures are labeled with their execution basis.

Plugin 0.1.21 · NeqSim 4.0.0-alpha.2 MCP runner · direct Python wheel 3.32.0. The original examples use 3.32.0. Check your installed runner with `mcp_stdio.py --doctor` before comparing results.

Ask “Use stable mode” for the latest non-prerelease or “Use development mode and report the NeqSim commit” for recent master changes. Both modes check GitHub at launch. Development builds the official source locally with Git and JDK 21+, then reuses the runner until master changes. A build can take several minutes. Keep related cases in one session or batch. These choices affect MCP calculations only.

| | Chapter | You learn to |
| --- | --- | --- |
| Overview | [What you can calculate](#what-you-can-calculate) | choose a calculation, see checked examples and know which still need qualification |
| 1 | [How it works](#1-how-it-works) | understand where the calculation runs and which route is used |
| 2 | [Get started](#2-get-started) | install, open the help and check that NeqSim can run |
| 3 | [Create a fluid](#3-create-a-fluid) | define a gas, a wet gas, an oil with heavy fractions or a reservoir fluid |
| 4 | [Fluid calculations](#4-fluid-calculations) | flash, saturation points, property tables, phase envelope, hydrates, gas quality, PVT tests |
| 5 | [Build a process and run it at steady state](#5-build-a-process-and-run-it-at-steady-state) | set up equipment, solve it and read the result |
| 6 | [Change a process and try a range of values](#6-change-a-process-and-try-a-range-of-values) | edit, compare and sweep |
| 7 | [Dynamic simulation](#7-dynamic-simulation) | follow a process over time after a disturbance |
| 8 | [Reports and flow diagrams](#8-reports-and-flow-diagrams) | get a process report, a flow drawing and tables |
| 9 | [Save and open a process](#9-save-and-open-a-process) | keep a model and continue in a later session |
| 10 | [Find a NeqSim workflow](#10-find-a-neqsim-workflow) | pick the right agent or skill for a study |
| 11 | [What to check every time](#11-what-to-check-every-time) | judge whether a result can be used |
| 12 | [When something goes wrong](#12-when-something-goes-wrong) | recognise and fix common problems |
| 13 | [Report a bug or suggest an improvement](#13-report-a-bug-or-suggest-an-improvement) | send feedback without leaving the chat |
| 14 | [Limits and what has been tried](#14-limits-and-what-has-been-tried) | know what this release does not do |

---

## What you can calculate

Start with a fluid or process, ask for the calculation and its checks, and keep the result's version, units and assumptions. The assistant discovers the tool schema and routes more involved engineering work to the pinned core or community workflow. A listed tool is not proof that every use of it is validated.

The [checked calculation gallery](https://github.com/equinor/neqsim-plugins/blob/main/docs/calculation-gallery/README.md) ran seven public synthetic cases with 3.32.0. They were replayed on the SHA-256-verified 4.0.0-alpha.1 MCP server through the plugin's local command-line client (Java 21), and all nine gallery checks passed. Times below are rounded wall times for this one warm-server replay, including the checks and plots, not service promises or 3.32.0 timing measurements. Startup/download is excluded. The [complete replay results and provenance](https://github.com/equinor/neqsim-plugins/blob/main/docs/calculation-gallery/replay-4.0.0-alpha.1.json) are saved separately from the original figures. The same nine checks passed in the [alpha.2 replay](https://github.com/equinor/neqsim-plugins/blob/main/docs/calculation-gallery/replay-4.0.0-alpha.2.json). No full chat-client conversation was tested.

| Calculation | Example prompt | What comes back | Evidence and replay time |
| --- | --- | --- | --- |
| Flash (`runFlash`) | “Flash this gas at my pressure and temperature; check component balances.” | Phase amounts, compositions and fluid properties | Gallery checked in 3.32.0 and replayed on alpha.1, about 1.2 s |
| Phase envelope (`getPhaseEnvelope`) | “Draw the bubble and dew lines and mark the operating point.” | Phase boundary points and extrema | Gallery checked in 3.32.0 and replayed on alpha.1, about 0.4 s |
| Properties, dew/bubble points, PVT and gas quality | “Give a pressure table, saturation point, differential liberation or gas quality.” | Tables and method-specific warnings | Original manual examples in chapter 4; not replayed here |
| Steady flowsheet (`runProcess`) | “Build the separator and compressor train and show balances.” | Solved streams, equipment duties and validation | Original manual chapter 5; the gallery uses a scrubber/compressor |
| Sensitivity and sweeps (`runParametricStudy`) | “Sweep compressor discharge pressure and compare duty.” | Parameter values and result series | Gallery checked in 3.32.0 and replayed on alpha.1, about 1.8 s |
| Model comparison (`crossValidateModels`) | “Compare SRK, PR and GERG-2008 for the same process.” | Same-case model spread | Gallery checked in 3.32.0 and replayed on alpha.1, about 0.8 s |
| Pipeline and hydrate margin (`runPipeline`, `runFlowAssurance`) | “Predict arrival pressure and temperature and show the hydrate margin along the line.” | Distance, pressure, temperature and equilibrium margin | Gallery checked in 3.32.0 and replayed on alpha.1, about 6.1 s |
| Relief screening (`runRelief`) | “Screen a blocked-outlet gas relief case with a stated basis.” | Required area, orifice and capacity | Gallery checked in 3.32.0 and replayed on alpha.1, about 0.01 s |
| Flare, surge and safety studies (`runFlareNetwork`, `runWaterHammer`, `runHAZOP`) | “Screen a flare network or water hammer case; show the assumptions.” | Hydraulic and safety-study results and findings | Alpha.1 discovery only; neither release qualified in this gallery |
| Sizing, utilities and materials (`sizeEquipment`, `designUtilities`, `runMaterialsReview`) | “Size the equipment and utilities and list screening assumptions.” | Sizing, utility and materials review | Alpha.1 discovery only; neither release qualified in this gallery |
| Reservoir and economics (`runReservoir`, `runFieldEconomics`) | “Run field production and compare economic cases.” | Production and economic results | Alpha.1 discovery only; neither release qualified in this gallery |
| Optimization (`runOptimization`) | “Optimize the operating point subject to these engineering limits.” | Candidate settings, constraints and objective | Alpha.1 discovery only; neither release qualified in this gallery |
| Dynamic run (`runDynamic`) | “Ramp the feed and show pressure, level and controller response.” | Time series and quality findings | Gallery checked in 3.32.0 and replayed on alpha.1, about 2.2 s |

### Worked examples from the gallery

The synthetic gas composition and complete input definitions are in the gallery. The values here are from the saved alpha.1 replay, rounded as indicated; the linked figures are the original 3.32.0 illustrations, not regenerated images of the replay.

- **Compression sweep:** “Remove the liquid at 30 bara and compress 50 t/h of feed. Show power and discharge temperature from 50 to 120 bara, with 75% isentropic efficiency.” At 90 bara SRK gives about 2,435 kW against CoolProp's 2,416 kW; the largest sweep difference was below the declared 3% tolerance. [Power figure](https://github.com/equinor/neqsim-plugins/blob/main/docs/calculation-gallery/figures/compressor-power.png).
- **Model comparison:** “Run the same scrubber, compressor and aftercooler at 90 bara with SRK, PR and GERG-2008.” The calculated powers are approximately 2,435, 2,375 and 2,416 kW; the spread is 2.47%, below the declared 5% cross-model comparison limit. Agreement between models is not measurement validation. [Model comparison table](https://github.com/equinor/neqsim-plugins/blob/main/docs/calculation-gallery/README.md#4-how-much-does-the-model-matter).
- **Pipeline and hydrates:** “Send 50 t/h through a 20 km, 250 mm line, inlet 90 bara and 40 °C, U = 5 W/m²K and seawater 4 °C. Show the hydrate margin if free water is present.” The replay gives 85.8 bara and 10.8 °C at arrival, versus the approximate heat balance of 10.1 °C (without Joule–Thomson cooling). The calculated equilibrium crossing is about 9.7 km. This is a thermodynamic screening, not a hydrate-formation or plugging prediction. [Profile figure](https://github.com/equinor/neqsim-plugins/blob/main/docs/calculation-gallery/figures/pipeline-hydrate.png).
- **Gas relief:** “Screen a blocked compressor outlet: 13.2 kg/s, 100 bara set pressure, 10% overpressure, 400 K, molar mass 20.8 g/mol, Z = 0.95 and k = 1.25.” The replay gives 729 mm² (orifice J); the independent critical-flow calculation gives 730 mm². This is a synthetic screening example, not a certified design. [Relief example and basis](https://github.com/equinor/neqsim-plugins/blob/main/docs/calculation-gallery/README.md#6-relief-valve).

For plots, drawings and data files, see [chapter 8](#8-reports-and-flow-diagrams). Always examine the engineering result rather than just the tool's success flag; see the version-specific [known problems](#known-problems-in-3320).

---

## 1. How it works

<p align="center">
  <img src="./assets/manual/how-it-works.png" alt="You ask the assistant. The assistant uses the NeqSim MCP server first and NeqSim from Python or Java only when needed. The process file is saved to your own storage." width="760">
</p>

You describe a calculation in plain language. The assistant starts NeqSim inside the session it works in, runs the calculation there and reports the result with units, the model used and any warnings.

### Two routes to NeqSim: the MCP server first

| | 1. NeqSim MCP server | 2. NeqSim from Python or Java |
| --- | --- | --- |
| What it is | NeqSim's official server with ready-made tools: flash, phase envelope, process simulation, sweeps, dynamic runs, reports and more | NeqSim's full programming interface, called from a script |
| When it is used | **Always tried first** | Only when no tool covers what you asked for, such as a model setting a tool does not offer or a result a tool does not return |
| What it needs | Java 21 and Python. Nothing to install | Java 21, Python and the `neqsim` Python package |
| Why this order | The tools check the input, report convergence and warnings in the same way every time, and need no installation | It can do everything NeqSim can, but the assistant writes the calculation itself, so check it more carefully |

The assistant should tell you which route it used. You can ask at any time:

> Which route did you use for this result, the MCP tool or Python? Which NeqSim version ran?

You can also steer it: "Use only the NeqSim MCP tools" or "Use NeqSim's Python interface for this, because I need a setting the tool lacks." The assistant must never drop a setting you asked for to make a tool work. If a tool cannot do it, it should say so and offer the second route.

### Two things to remember

- **The session is temporary.** When it ends, files inside it are gone. Save your process to storage of your own ([chapter 9](#9-save-and-open-a-process)).
- **Nothing is sent to a calculation service.** The plugin has no server of its own. The session may still be a cloud machine run by your assistant's provider, so use only data you are allowed to use there.

---

## 2. Get started

**Install** the plugin as shown on the [plugin page](README.md#install).

**Open the help.** In Claude Code type `/neqsim:help`. In any client you can write "NeqSim help". The help shows what to ask and opens this manual.

**Check that NeqSim can run.**

> Check whether NeqSim can run here.

NeqSim needs **Java 21 or newer** and **Python 3.10 or newer**. The first calculation downloads the NeqSim program (about 95 MB) once. In our test that first calculation took 9 seconds and the next one 4 seconds.

| If the assistant says | What to do |
| --- | --- |
| Java was not found, or is older than 21 | Use a session that has Java 21, or install it on the machine the assistant runs on |
| The runner could not be downloaded | The session has no access to GitHub. Allow it, or use a session that has |
| Everything is ready | Go on |

> **Important:** If NeqSim cannot run, the assistant must say so and must not give you numbers. If you are unsure where a number came from, ask "Did you run NeqSim for this?"

---

## 3. Create a fluid

A fluid is a list of components with amounts, plus an equation of state. Every calculation starts from one.

### Name the components and the amounts

> Create a fluid with 85 mol% methane, 10% ethane and 5% propane. Use SRK.

- Give **mol%** or **mole fractions** and say which. Name every component, including water.
- If you are unsure of a component name, ask: "Which NeqSim component names contain 'glyc'?" NeqSim answers with the names it knows.
- Percentages are accepted and rescaled. NeqSim adds a note when the amounts sum to 100 and not to 1.

### Choose the equation of state

| Fluid | Ask for |
| --- | --- |
| Dry natural gas, oil and gas without water | SRK or PR |
| Water, glycols (MEG, TEG) or methanol present | CPA |
| Natural gas where high accuracy of density matters | GERG-2008 |
| Dense CO₂ where density accuracy matters (supported composition and phase region) | GERG-2008 |

For dense CO₂ transport or injection, check density against a suitable reference at the actual pressure, temperature and composition. In the reported pure-CO₂ cases (4–40 °C, 100–200 bara), GERG-2008 agreed with the reference within about 0.03% ([Colab #970](https://github.com/EvenSol/NeqSim-Colab/issues/970)); this is not a general qualification of mixtures, wet streams or near-critical states. Selecting GERG-2008 for density does not fix viscosity on the pinned MCP runner (see [known limits](#14-limits-and-what-has-been-tried)).

NeqSim also offers PC-SAFT and UMR-PRU. If you have no preference, say so and ask the assistant which model it chose and why.

### Check parallel branches with UMR-PRU

On NeqSim 3.32.0 and the 4.0.0-alpha.1 server, parallel branches can share
mutable UNIFAC data. With UMR-PRU or UMR-PRU-MC, identical inputs can give
different power, temperature or duty even when the quality gate passes.
This includes a pump and compressor on different separator outlets.

Ask for a second run from a fresh model and compare each branch. Agreement
between two runs cannot rule out an intermittent error. For a reference,
run the same process sequentially in Java with
`process.runSequential(java.util.UUID.randomUUID())`, or use a build containing
[the independent fluid copies fix](https://github.com/equinor/neqsim/pull/6492).
Check which NeqSim build actually ran before relying on the result.

### Wet gas

> Create a fluid with 90 mol% methane and 10 mol% water. Use CPA.

### Oil with heavy fractions

For an oil you give the light components by name, the heavier cuts with their molar mass and density, and the heaviest part as a plus fraction.

> Characterize this oil with PR: nitrogen 0.5, CO2 1.0, methane 45, ethane 6, propane 5, i-butane 1, n-butane 2.5, i-pentane 1, n-pentane 1.5 mol%. Cuts: C6 2.0% (86 g/mol, 0.664 g/cm3), C7 3.0% (96, 0.738), C8 3.5% (107, 0.765), C9 5.1% (121, 0.781). Plus fraction C10+ 22.9% (313.8 g/mol, 0.916 g/cm3). Reservoir temperature 106 °C. Lump the plus fraction into 6 groups.

NeqSim splits the plus fraction, groups it and returns the bubble point, gas-oil ratio, densities and the grouped composition. Say what was measured and what you assumed. The assistant should report which parameters it tuned, if any.

### Reservoir fluid from a file

If you have an Eclipse E300 fluid file, attach it and say so. The plugin bundles the fluid file with your process into one case file ([chapter 9](#9-save-and-open-a-process)).

---

## 4. Fluid calculations

Each example below was run. The result line shows what NeqSim returned.

### Phase split and properties (flash)

> Flash 90 mol% methane and 10 mol% water at 20 °C and 40 bara with CPA. Report both phase compositions and check the component balances.

Result: a gas and an aqueous phase. The gas holds 687 ppm (mol) water and has a density of 28.3 kg/m3.

### Compare two models

> Run the same flash with PR and tell me how the water content differs.

Result: 526 ppm water in the gas, and NeqSim marks the PR result for engineering review because PR is not made for water. Keep such warnings.

### Dew point and bubble point

> What is the dew point temperature of 85% methane, 10% ethane, 5% propane at 50 bara with SRK?

Result: -28.3 °C. For the bubble point pressure at -80 °C NeqSim gives 39.0 bara.

### Properties over a range

> Give me density, viscosity, heat capacity and compressibility factor of that gas at 25 °C from 10 to 100 bara.

Result: a table. At 10 bara the density is 7.80 kg/m3 and Z is 0.975. At 40 bara they are 33.8 kg/m3 and 0.901.

### Phase envelope

> Calculate the phase envelope for 85% methane, 10% ethane and 5% propane with SRK. Give the cricondenbar and cricondentherm, and plot it.

<p align="center">
  <img src="./assets/manual/phase-envelope.png" alt="Phase envelope with the bubble line, the dew line, the critical point, a cricondenbar of 75.1 bara and a cricondentherm of -27.7 °C" width="640">
</p>

**Wet gas and gas with inhibitors.** Include water, methanol or glycol in the feed.
Use an association model such as SRK-CPA where suitable for the mixture, and check
which liquid phase appears. Older runners can reach the tracing limit with these
feeds. For a targeted dew-line study, choose a pressure range and bracket the
appearance of the relevant liquid with multiphase temperature–pressure flashes
at each pressure. Report only the range and phases you verified.

If `getPhaseEnvelope` returns a nonempty `data.separatedComponents`, label
`data.envelope` and its extrema as results for the feed with those components
removed. Plot `data.aqueousDewLine` separately when it contains points. An empty
aqueous curve leaves the aqueous condensation boundary unresolved. Use the full
feed at the operating pressure to check for liquid, since liquid can form outside
the reduced-composition envelope. Check the warning and avoid using the reduced
extrema for whole-feed limits, especially for alcohol-rich or CPA cases. See the
[core example and limits](https://github.com/equinor/neqsim/blob/353c1e39dd0fbe88d2d9266895f39b9214827075/docs/pvtsimulation/phase_envelope_guide.md).

### Hydrate margin

> What is the hydrate margin for 90 mol% methane and 10 mol% water at 100 bara and 5 °C? Use CPA.

The margin is the operating temperature minus the hydrate temperature. A negative value means the fluid is colder than hydrate equilibrium. Give an inhibitor such as MEG as part of the composition.

### Scale in an analysed brine (MCP, version-qualified)

> For an invented brine at 80 °C and 100 bara, estimate the barite saturation index and amount of scale for Na 28,000, Cl 46,000, SO₄ 180, HCO₃ 320, Ba 120 and Ca 1,800 mg/L, pH 6.4. Compare the four scale analyses and show the quality gates and warnings.

**Runtime matters.** The common mg/L input below was replayed through the plugin's local MCP client on the published [NeqSim v4.0.0-alpha.2 prerelease](https://github.com/equinor/neqsim/releases/tag/v4.0.0-alpha.2), after checking the runner's published SHA-256 `b8c2c3381443319b9786c8381a56940d2f4a3a8b028773143918961bd1764925`. It is not a claim that the stable or historical pinned runner supports this input. In a session, confirm the actual runner version and advertised schema before sending the inputs; if unsupported, report that limitation instead of silently changing units or using a different calculation. The plugin's development mode builds current master; that is a different runtime and needs its own replay.

Send this JSON as the `chemistryJson` argument of `runChemistry`:

```json
{
  "analysis": "electrolyteScale",
  "temperature_C": 80,
  "pressure_bara": 100,
  "pH": 6.4,
  "na_mgL": 28000,
  "cl_mgL": 46000,
  "so4_mgL": 180,
  "hco3_mgL": 320,
  "ba_mgL": 120,
  "ca_mgL": 1800
}
```

Use the same water for the other calls, changing only `analysis` and adding `"mineral": "BaSO4"` for the single-mineral equilibrium call. The versioned example produced these values:

| Analysis | Additional input | Initial barite SI (log₁₀ of saturation ratio) | Barite mg/L | Quality gate |
| --- | --- | ---: | ---: | --- |
| `electrolyteScale` | — | 1.549 | not calculated | passed |
| `multiMineralScale` | — | 1.549 | 193.6 | passed |
| `electrolyteScaleEquilibrium` | `mineral: BaSO4` | 1.554 | 193.8 | warning |
| `electrolyteMultiScaleEquilibrium` | — (minerals selected by runner) | 1.554 | 193.8 | warning |

All eight calls (each analysis with 80 °C and, separately, 353.15 K) returned success and identical corresponding results across the two temperature units. For the equilibrium examples the runner reports g per litre of brine, converted here to mg/L; do not confuse the saturation ratio itself with its logarithm. These are synthetic consistency checks, not mineral-data or plant qualification. The equilibrium warnings are material: the sulfate calculation does not use the supplied pH, the multi-equilibrium route does not combine carbonate scale with Ba/Sr sulfate scale, and both report `publicationReady: false`. The positive SI alone is not an inhibitor dose or precipitation-rate prediction.

For a reproducible command-line replay from a checkout of the plugin repository, obtain the official prerelease JAR using the link above, verify its published SHA-256, and select that trusted local artifact explicitly (Linux shell example; Windows not replayed):

```bash
python docs/calculation-gallery/scale_examples.py > scale-inputs.json
NEQSIM_MCP_JAR=/path/to/verified/neqsim-mcp-server-4.0.0-alpha.2-runner.jar \
  python plugins/neqsim/skills/neqsim/scripts/mcp_stdio.py \
  --batch runChemistry --input scale-inputs.json > scale-results.jsonl
python docs/calculation-gallery/scale_examples.py --check scale-results.jsonl
```

The [replay checker](../../docs/calculation-gallery/scale_examples.py) checks the four analysis identities, status, quality gates, equilibrium pH warning and non-publication status, barite values and Celsius/Kelvin parity. For full analysis-specific inputs, charge-balance changes, water mass and qualification boundaries, see the [core chemistry MCP guide](https://github.com/equinor/neqsim/blob/v4.0.0-alpha.2/docs/chemistry/mcp.md#one-water-analysis) and [Colab issue #1014](https://github.com/EvenSol/NeqSim-Colab/issues/1014).

### Gas quality by a standard

> Calculate the calorific value and Wobbe index of that gas by ISO 6976.

Result: superior calorific value 43.48 MJ/Sm3, Wobbe index 53.83 MJ/Sm3, relative density 0.652.

### PVT laboratory tests

> Find the saturation pressure of this oil at 50 °C and simulate a constant mass expansion from 300 to 50 bara.

NeqSim simulates constant mass expansion, constant volume depletion, differential liberation, separator tests, swelling tests, gas-oil ratio and viscosity. For the feed of the process example in chapter 5 the saturation pressure at 50 °C is 251 bara.

---

## 5. Build a process and run it at steady state

A process is one or more feed streams and an ordered list of equipment. Steady state means the process as it runs when nothing changes with time.

> Use NeqSim to build a two-stage separation. Feed: 100,000 kg/hr at 50 °C and 60 bara with 70 mol% methane, 8% ethane, 5% propane, 1.5% i-butane, 2.5% n-butane, 1.5% n-pentane, 2% n-hexane, 7.5% nC10, 1.5% CO2 and 0.5% nitrogen. Use SRK. HP separator, a valve down to 10 bara, then an LP separator. Show the stream table and check the mass and energy balance.

<p align="center">
  <img src="./assets/manual/process-flow-drawing.png" alt="Process flow drawing: feed to the HP separator at 60 bara, liquid through the LP valve to the LP separator at 10 bara, gas leaving from both separators" width="820">
</p>

Result: 45,183 kg/hr of liquid from the LP separator at 41.1 °C.

**What you can put in a process.** The examples in this manual use streams, separators, valves, heaters, coolers, compressors, mixers, splitters, recycles and a shutdown valve. NeqSim has many more, including pumps, heat exchangers, columns and pipelines. To see a ready-made model, ask:

> Show me a NeqSim example of a process with compression and cooling.

**How to describe it well**

- List the equipment in the order the fluid passes through it.
- Say where each outlet goes: "the liquid from the HP separator goes to the valve".
- Give pressures as absolute (bara) and say which temperature and flow units you use.
- For a recycle, say which stream returns and where.

> **Tip:** Ask for "the stream table and the mass and energy balance" every time. It costs nothing and shows at once whether the model is sound.

### Start from a ready-made process

The plugin has a [process library](./skills/neqsim/library/README.md): steady-state and dynamic cases on different fluids (oil, lean and rich gas, wet gas with CPA), each with a draw.io drawing. Ask:

- "Show me the process library."
- "Show the gas compression case and its drawing." You get the description, the units, the numbers you can change, the process flow drawing shown in the chat (a picture made by NeqSim's process report) and a `.drawio` file to open in draw.io.
- "Run the gas compression case with export pressure 180 bara." The drawing is made again from the changed process, so it always matches what ran.
- "Save that as my-export-180." It goes in your private folder, not in the shared library.
- "Add this process to my library." Give the process JSON, or ask the assistant to build it first. It is checked, stored and drawn.
- "Share my-export-180 with everyone." For a public case only. It prepares a pull request on your fork of the plugin repository.

Your own cases are marked confidential until you say they may be shared, because a fluid composition can identify a field. A case marked `demonstration` or `experimental` has notes to read first. For the dynamic cases, read the trend check: in 3.32.0 the quality gate can say passed for pressures that are not physical.

---

## 6. Change a process and try a range of values

### Change one thing

> Lower the LP valve outlet pressure to 5 bara and show what changed.

Result: the LP liquid becomes 43,570 kg/hr. Ask for a before-and-after table to see every stream that moved.

### Try a range

> Show the LP separator liquid rate for LP pressures from 3 to 25 bara, and plot it.

<p align="center">
  <img src="./assets/manual/pressure-sweep.png" alt="LP liquid rate rising from 42.4 thousand kg/hr at 3 bara to 47.3 thousand kg/hr at 25 bara" width="640">
</p>

NeqSim solves the process once for each value. You can vary more than one input and ask for several results in the same table.

### Larger processes

A process with about 20 units or more gives a long reply, and NeqSim leaves parts of it out. Ask:

> Give me a compact stream and equipment table for the whole process, and tell me if anything was left out of the reply.

---

## 7. Dynamic simulation

A dynamic simulation follows the process over time: what happens during the seconds and minutes after something changes.

### What the model needs

A steady-state model is not automatically a good dynamic model. For a dynamic run the process needs:

- **valves on the outlets** of each vessel, so pressure and level have something to act on,
- **vessel sizes**, because they set how fast levels and pressures move,
- **controllers**, such as a level controller on each separator. NeqSim adds standard ones when you give none,
- **a disturbance**: a feed pressure or feed flow that changes with time.

### Example

NeqSim publishes a three-stage separation with recompression that is prepared for this: 24 units with level controllers, anti-surge controllers and a high-pressure trip on the inlet.

> Run NeqSim's three-stage recompression example dynamically for 5 seconds with a 0.5 second step. Raise the feed pressure from 60 to 65 bara and the feed rate from 50,000 to 51,000 kg/hr during the first 3 seconds. Show the feed pressure and the inlet shutdown valve opening against time.

<p align="center">
  <img src="./assets/manual/dynamic-trip.png" alt="Feed pressure rises from 60 to 65 bara and passes the trip setting of 63 bara. The trip acts at 2.0 seconds and the inlet shutdown valve is closed at 4.0 seconds" width="640">
</p>

Result: the feed pressure passes the trip setting of 63 bara, the trip acts at 2.0 s and the inlet shutdown valve is fully closed at 4.0 s. NeqSim also returns pressures, levels and temperatures for every vessel, and the controller outputs, at each time step.

> **Warning:** Read the trends before you trust a dynamic run. We ran the simple two-stage model from chapter 5, which has no valves on its gas outlets, with a feed rate rising by 10%. NeqSim reported the run as passed although the separator pressure climbed from 60 to 1,620 bara, which is not physical. A sudden 20% step in feed rate on the same model stopped with a convergence error. Build the model for dynamics first, and change the feed gradually.

---

## 8. Reports and flow diagrams

### Process study report

> Make a process study report for this model.

The assistant fetches NeqSim's report tool and runs it on your saved process. For the two-stage example this took about 9 seconds. You get:

| Item | Format |
| --- | --- |
| Process flow drawing with equipment symbols and numbered streams | SVG, PNG, PDF |
| Block flow diagram | SVG, PNG, PDF |
| Stream, composition and equipment tables | CSV, Excel |
| Mass, component and energy balances | in the report and as data |
| Report | Word |
| Validation report (40 checks for the example) | Markdown, JSON |

- The report is marked **SCREENING - basis not confirmed** until a person fills in and confirms the engineering basis. Fields it does not know read "unavailable - TO BE CONFIRMED". Nothing is invented.
- The session needs access to GitHub and to the Python package index. A PDF of the Word report needs Microsoft Word, which a cloud session normally lacks.

### Flow diagram only

> Draw the process flow diagram for this model in colour, on one sheet.

Drawings are A3 and black and white unless you ask. You can ask for colour (gas, oil and water lines get their own colours), a larger sheet (A2 or A1) or the whole process on one sheet. A 21-unit process fitted on one A1 sheet in our test. On A3 NeqSim refuses a single sheet for that size and says so.

For a quick sketch in the chat, without the report tool, ask for "a simple flowsheet diagram". It shows the equipment and connections only.

### Figures and reports by request

| Ask for | Route and output |
| --- | --- |
| “Plot arrival temperature and pressure against distance, with the hydrate margin.” | Chart the named arrays returned by the actual calculation, with units, model and basis. |
| “Draw a process flow diagram with numbered streams.” | NeqSim process-report drawing; use PNG/SVG for chat and PDF or draw.io where available. |
| “Make a Word process study report with validation findings.” | Use the pinned `process-study-report` workflow and check the resulting document against the solved case. |
| “Give me stream, equipment and sweep data in Excel.” | Use the process-report workbook or export the checked tool result table with units and provenance. |

Do not use the MCP `generateReport` or `generateVisualization` tools for 3.32.0: reports could be empty or misleading and plotted phase-envelope axes and operating points could be wrong ([#636](https://github.com/EvenSol/NeqSim-Colab/issues/636), [#637](https://github.com/EvenSol/NeqSim-Colab/issues/637)). These general tools were not requalified by the alpha.1 gallery replay. Use the native report workflow or plot the named numerical results directly; do not add invented data to a chart.

---

## 9. Save and open a process

### Save

> Save this process as a file I can keep.

You get a small text file (JSON) that describes the fluid and the equipment. It holds **no results**. NeqSim calculates them again each time.

| Where | Good for | How to ask |
| --- | --- | --- |
| Download | Any assistant | "Give me the process file to download." |
| Project files | Claude Projects, or attaching the file to the next chat | Download the file, then add it to the project or attach it to the next chat |
| Google Drive | When the Drive connector is switched on | "Save the process file to my Google Drive in the folder NeqSim processes." |
| A git repository | When the model belongs with other project files | "Commit the process file to this repository." |

Three habits make this reliable:

1. **Save after every change you want to keep.** The file does not update by itself.
2. **Give the file a name you will recognise**, such as `two-stage-separation-rev3.json`. Keep earlier revisions if you may want to go back.
3. **Write down one result with the file**, such as "LP liquid 45,183 kg/hr". You use it when you open the file again.

> **Important:** The file contains the full fluid composition and the operating conditions. Keep it only where that data is allowed to be.

### Open

Attach the file, or say where it is, and ask:

> Load the attached process file, run it again and tell me the LP separator liquid rate. Last time it was 45,183 kg/hr.

With the same NeqSim version the numbers match. If they do not, ask which NeqSim version ran and compare it with the version at the top of this manual.

### Check the initial gas in place

Ask for a reservoir depletion study with 38 GSm³ initially in place and
production of 10 MSm³/day. Check that the installed `runReservoir` schema
includes `gasInPlace_GSm3` before running this example. It requires a server
containing [the reservoir volume fix](https://github.com/equinor/neqsim/pull/6483).
The 4.0.0-alpha.1 server predates that change.

```json
{
  "reservoirJson": {
    "gasInPlace_GSm3": 38,
    "model": "SRK",
    "reservoirTemperature_C": 92,
    "reservoirPressure_bara": 265,
    "components": {
      "nitrogen": 0.012,
      "CO2": 0.018,
      "methane": 0.915,
      "ethane": 0.035,
      "propane": 0.013,
      "n-butane": 0.007
    },
    "producers": [
      {
        "name": "Wells",
        "flowRate": {
          "value": 10,
          "unit": "MSm3/day"
        }
      }
    ],
    "simulationYears": 8,
    "timeStepDays": 30
  }
}
```

The input is **38 billion standard cubic metres** at 15 °C and 1.01325 bara.
Check that the first value of `data.gasInPlace_GSm3` is 38 before interpreting
the forecast. This synthetic case starts at 265 bara and falls to about
61.1 bara after eight years. It assumes the specified production schedule.

Use `gasVolume_m3` only for the gas volume at reservoir conditions. The
legacy `gasVolume_Sm3` also means reservoir volume despite the suffix.
Never enter 38 billion in that field for this case or combine both bases.

### Processes with a reservoir fluid file

When a process uses an E300 fluid file, the plugin stores the process and the fluid file together in one case file. Keep that case file and open it the same way. It holds the full fluid data.

---

## 10. Find a NeqSim workflow

NeqSim and its community publish agents and skills for specific studies: PVT, flow assurance, process design, field development, safety and more. The plugin carries an index of 149 agents and 326 skills.

> Show a 3D illustration from reservoir to topside with the well, flowline, riser and inlet separator. Label solved pressures and temperatures and identify assumed geometry.

The joined view needs Python 3.11 or newer. Use the full community pack for
the rendering code and its dependencies. Use the subsea workflow for a
multi-well layout and the reservoir grid viewer for a simulation grid.

> Which NeqSim agent and skill should I use for a PVT laboratory report?

The assistant answers with links to the exact published versions. Finding a workflow is not the same as running it. Ask what it needs before you start.

For a PVT laboratory report, expect the assistant to review the sample first and to ask which plus-fraction method you want (Pedersen or Whitson gamma). For Whitson gamma it must ask you for the two gamma parameters and not pick them itself. A sample with unresolved contamination is put on hold.

---

## 11. What to check every time

| Check | Ask |
| --- | --- |
| It ran | "Did you run NeqSim for this, and by which route?" |
| It converged without warnings | "Were there warnings? What does the quality gate say?" A calculation can finish and still be marked as failed, for example when a valve is set to raise pressure |
| Balances close | "Show the mass, component and energy balance errors." |
| Units and pressures are what you meant | bara or barg, kg/hr or Sm3/d, °C or K |
| The model suits the fluid | For water, glycols or methanol, ask for CPA |
| It is a model result | It is not validated against measurements unless you supplied them and asked for the comparison |

---

## 12. When something goes wrong

| What you see | Likely reason | What to do |
| --- | --- | --- |
| "Java 21+ not found" | The session has no Java | Use a session with Java 21, or install Java where the assistant runs |
| The first calculation is slow | The one-time download of NeqSim | Wait. Later calculations are faster |
| A note that mole fractions sum to 100 | You gave percentages | Nothing is wrong. NeqSim rescales them |
| The reply says part of it was left out | The process is large | Ask for the compact stream and equipment table ([chapter 6](#6-change-a-process-and-try-a-range-of-values)) |
| A setting you asked for was not used | The tool does not offer it, such as a mixing rule | The assistant must tell you. Ask it to use the Python route for that setting ([chapter 1](#1-how-it-works)) |
| Numbers differ from last time | A different NeqSim version, or a changed file | Ask which version ran and compare the process files |
| The process is gone after a break | The session ended | Open your saved file ([chapter 9](#9-save-and-open-a-process)). If you did not save, build the model again |
| The report could not be made | No access to GitHub or to Python packages | Use a session with that access, or ask for tables in place of the report |
| A dynamic run shows impossible pressures | The model has no outlet valves or controllers | Prepare the model for dynamics ([chapter 7](#7-dynamic-simulation)) |

If none of this helps, report it ([chapter 13](#13-report-a-bug-or-suggest-an-improvement)).

---

## 13. Report a bug or suggest an improvement

You can do this from the chat. In Claude Code type `/neqsim:report-issue`, or in any client write:

> Report this as a NeqSim bug.

> I have a suggestion for the NeqSim plugin: ...

The assistant then:

1. **Works out where it belongs.** A calculation, model or tool problem goes to NeqSim. An installation, start-up or guidance problem goes to the plugin. A problem with a published agent or skill goes to its own repository.
2. **Writes the report for you**: what happened, what you expected, the steps to reproduce it and the versions in use (plugin, NeqSim, Java, Python, operating system).
3. **Shows you the text and gives you a link.** The link opens a new issue on GitHub with the text filled in. You read it and press submit. You need a GitHub account.

> **Important:** Nothing is sent without you. The report must not hold your compositions, well, field or asset names, or project figures. The assistant should reproduce the problem with a public or invented case and ask you before it includes anything of yours.

You can also write directly at [NeqSim discussions](https://github.com/equinor/neqsim/discussions).

---

## 14. Limits and what has been tried

**Known limits in this release**

- A compressor set to use a performance map without any map fails with an unclear error. Give a map, or do not ask for one to be used.
- Replies for processes of about 20 units are shortened ([chapter 6](#6-change-a-process-and-try-a-range-of-values)).
- A dynamic run can be reported as passed with results that are not physical ([chapter 7](#7-dynamic-simulation)).
- Subsea network studies cover production and water injection. Gas injection and gas lift lines cannot be studied with NeqSim's subsea study tool in this release.
- Separator utilization figures can use a different basis than the mechanical sizing. Ask which basis a utilization number uses.

The [process guide](https://github.com/equinor/neqsim-plugins/blob/main/docs/process-models.md) and the [SURF guide](https://github.com/equinor/neqsim-plugins/blob/main/docs/surf-studies.md) have the details.

### Pure CO₂ and hydrogen viscosity on alpha.1

The earlier **4.0.0-alpha.1** MCP runner had transport-property limitations, separate from equation-of-state density accuracy. The reporter measured the following deviations below the reference viscosity on that runner ([Colab #938](https://github.com/EvenSol/NeqSim-Colab/issues/938), [#939](https://github.com/EvenSol/NeqSim-Colab/issues/939#issuecomment-8196349927)):

| Pure fluid | Reported conditions | Viscosity deviation |
| --- | --- | --- |
| CO₂ | 10 °C, 50–200 bara | 7–17% low |
| Hydrogen | 25 °C, 100–900 bara | 10–15% low |

Selecting GERG-2008 alone does not correct the pinned runner's viscosity, and a successful flash is not a transport-property qualification. Do not apply a fixed percentage correction or use these values unqualified for pressure-drop or equipment sizing. The historical 3.32.0 direct-wheel route is also affected; do not assume switching to it resolves the problem.

Later **master builds** include pure-fluid viscosity defaults and optional model selection/reporting ([core #6563](https://github.com/equinor/neqsim/pull/6563), [#6564](https://github.com/equinor/neqsim/pull/6564), [#6570](https://github.com/equinor/neqsim/pull/6570)). The [30 December packaged master replay](https://github.com/EvenSol/NeqSim-Colab/issues/939#issuecomment-8138174610) tested 13 transport cases through the MCP client, including pure hydrogen at 25 °C and 900 bara (11.872833 µPa·s with default and `Muzny_mod`), an applicability warning for explicitly selected friction theory, and rejection of `Muzny_mod` on a hydrogen/methane blend. The [CO₂ replay](https://github.com/EvenSol/NeqSim-Colab/issues/938#issuecomment-8138162775) at 10 °C and 100 bara gave 98.166233 µPa·s with SRK and 98.242531 µPa·s with GERG-2008, reporting `CO2DefaultViscosityMethod`. These are results for a verified master artifact, not evidence of a corrected pinned release.

For an engineering calculation requiring these properties, ask the assistant to identify the actual runner version/build, check whether its tool schema supports transport selection, report the selected per-phase viscosity method and applicability warnings, and compare the result with a suitable independent reference at the requested state. The local launcher can use an explicitly selected trusted runner via `NEQSIM_MCP_JAR` (see the [README](https://github.com/equinor/neqsim-plugins/blob/main/README.md)). Otherwise use a separately qualified reference method or report the limitation without using the suspect viscosity as a design basis. Do not apply pure-fluid reference correlations to mixtures; CO₂ density and conductivity qualification remain separate from viscosity. Source changes do not change the pinned runtime until it is updated and replayed.

### Known problems in 3.32.0

These are historical reports for the direct-wheel/legacy runner release. Upstream source fixes or a closed issue do not prove the correction is present in an installed runtime. The alpha.1 gallery checks are not a retest of all these defects. Keep the workaround for affected releases until the installed version is verified with the relevant regression.

| Issue | Historical problem and what to do |
| --- | --- |
| [#634](https://github.com/EvenSol/NeqSim-Colab/issues/634), [#635](https://github.com/EvenSol/NeqSim-Colab/issues/635), [#645](https://github.com/EvenSol/NeqSim-Colab/issues/645) | CO₂ corrosion can use wrong composition, pH or mass-transfer rates. Do not rely on the affected tools. Check the gas partial pressures and aqueous pH basis and use a qualified direct correlation; check every assumed input for cooldown and erosion. |
| [#636](https://github.com/EvenSol/NeqSim-Colab/issues/636), [#637](https://github.com/EvenSol/NeqSim-Colab/issues/637) | Empty/misleading reports or incorrect chart axes. Use process-report or plot named numerical outputs. |
| [#638](https://github.com/EvenSol/NeqSim-Colab/issues/638) | Historic Norwegian petroleum-tax regime was used for current-year calculations. Confirm the actual regime and check against an independent cash-flow model. |
| [#639](https://github.com/EvenSol/NeqSim-Colab/issues/639) | Economics hid tariff assumptions and had volume/decline errors. Specify tariffs and check annual volumes, rates and cash-flow totals independently. |
| [#641](https://github.com/EvenSol/NeqSim-Colab/issues/641) | Water-hammer wave speed could be too high. Do not use the affected automatic speed for water; give an independently justified pipe wave speed and check the result. |
| [#644](https://github.com/EvenSol/NeqSim-Colab/issues/644) | Workflow steps did not reliably receive the preceding result. Run one tool at a time, check it, and explicitly transfer its solved stream conditions. |
| [#646](https://github.com/EvenSol/NeqSim-Colab/issues/646) | TVP/RVP of a two-phase gas stream could be reported as zero. Calculate for a separately solved liquid-product stream and check saturation convergence. |
| [#647](https://github.com/EvenSol/NeqSim-Colab/issues/647) | Off-spec could appear as calculation failure; optimization methods and variable addresses were unclear. Read the per-specification values, distinguish off-spec from solver failure and discover accepted methods and addresses before optimizing. |
| [#648](https://github.com/EvenSol/NeqSim-Colab/issues/648) | Default pipeline solver could ignore heat transfer. Use checked two-fluid thermal routing in the affected release, and compare with an isothermal/zero-heat-transfer control. |
| [#649](https://github.com/EvenSol/NeqSim-Colab/issues/649) | Control valves could start fully open. Specify a design-consistent starting opening (the gallery uses 50%) and check the steady initialization, controller output and saturation. |

**What has been tried**

The original chapter examples were run with NeqSim 3.32.0 from the command line in a Claude cloud session. The gallery was also replayed in a ChatGPT execution session using the plugin’s command-line MCP client on the 4.0.0-alpha.1 server: seven cases and nine passed checks. This was a tool replay, not a natural-language chat-client prompt test. Saving to Google Drive and opening the file again was tried with an earlier release. A full conversation in Claude, ChatGPT, VS Code or Copilot has not been checked for this release, so the wording of the assistant's answers will differ from the examples.
