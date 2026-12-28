<p align="center">
  <img src="./assets/neqsim-logo.png" alt="NeqSim" width="120">
</p>

# NeqSim plugin user manual

This manual is for people who use the plugin by talking to an assistant (Claude, ChatGPT, Copilot or Codex). You do not run commands yourself. The manual shows what to ask, with examples that were run with NeqSim 3.32.0, and the numbers and figures come from those runs.

Plugin 0.1.17 · NeqSim 4.0.0-alpha.1 server. The examples below were run with 3.32.0, so your numbers can differ.

| | Chapter | You learn to |
| --- | --- | --- |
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

### Hydrate margin

> What is the hydrate margin for 90 mol% methane and 10 mol% water at 100 bara and 5 °C? Use CPA.

The margin is the operating temperature minus the hydrate temperature. A negative value means the fluid is colder than hydrate equilibrium. Give an inhibitor such as MEG as part of the composition.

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

NeqSim and its community publish agents and skills for specific studies: PVT, flow assurance, process design, field development, safety and more. The plugin carries an index of 146 agents and 323 skills.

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

**What has been tried**

The calculations behind the examples were run with NeqSim 3.32.0 from the command line in a Claude cloud session. The numbers and figures in this manual come from those runs. Saving to Google Drive and opening the file again was tried with an earlier release. A full conversation in Claude, ChatGPT, VS Code or Copilot has not been checked for this release, so the wording of the assistant's answers will differ from the examples.
