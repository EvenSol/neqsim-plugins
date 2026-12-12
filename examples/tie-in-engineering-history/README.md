# Tie-in engineering history

An agent explores how much oil an existing host can take from four new subsea wells, with NeqSim as the physics engine and every trial recorded. The case is the NeqSim counterpart of an agent-driven design study in other industries: the agent states a hypothesis, changes the model, runs it, checks the whole facility against its limits and decides what to try next.

All data are synthetic. The result is a screening exercise and a demonstration of the workflow. It is not a design basis.

[`article.html`](article.html) is an illustrated version of this page, with what the approach opens up next. Download it and open it in a browser.

![The case: four subsea wells into an existing host](figures/case.svg)

## The case

| Part | Model |
| --- | --- |
| Wells | W1 to W4, linear inflow, 2500 m tubing (Beggs and Brill), wellhead choke |
| Subsea | Two templates, two flowlines to a PLEM, an 8 km trunkline and a 350 m riser, solved with `LoopedPipeNetwork` (Newton-Raphson) |
| Host | Existing production of 450 t/h, three-stage separation, LP and MP recompression, gas export at 150 bara |
| Decisions | Arrival pressure, second-stage pressure, oil heater temperature, trunkline diameter, four choke openings |
| Objective | Export oil, Sm3/d |
| Host limits | Export compressor 5.5 MW, recompression 6.2 MW, inlet separator K 0.11 m/s, export oil RVP 0.83 bara, oil heater 5 MW |

Two fidelities are used. Screening runs the network at a fixed 60 °C and takes about 15 s. Verification mixes compositions from the 90 °C reservoir and loses heat to a 4 °C sea, and takes about 80 s.

## How the work runs

![The work process](figures/process.svg)

## What happened

The agent ran 27 trials and recorded 15 decisions in about 15 minutes of model time. The full record is in [HISTORY.md](HISTORY.md) and [history.jsonl](history.jsonl).

| Step | Trials | Result |
| --- | --- | --- |
| Reference | T-001 | 20 471 Sm3/d with the host as operated and all new wells open. Tightest limit: recompression at 95% |
| Local improvement, system failure | T-002, T-003 | Arrival pressure 40 bara raised the well rate by 14%, but the export compressor needed 172% of its rating and the inlet separator 119%. Rejected |
| Wrong hypothesis | T-005 | A higher second-stage pressure was expected to unload recompression. It raised the load. Rejected |
| Model artefact | T-004 | The oil heater was cooling the oil. The trial was parked, the model corrected and the reference re-run (T-006) |
| Solver failure | T-008 | The network did not converge at 63 bara. Recorded as unknown, with no conclusion drawn. The neighbours at 61 and 65 bara converged |
| Design change | T-010, T-014 | A larger trunkline lowers back-pressure on the wells without lowering the compressor suction pressure |
| Best screening design | T-018 | 64 bara arrival, 11 bara second stage, heater off, 0.40 m trunkline: 21 722 Sm3/d, +6.1%, export compressor at 97% |
| Mistake in verification | T-020 to T-023 | The first verification runs had no heat loss configured and the fluid arrived at 91 °C. Parked by D-014, model revised |
| Verification | T-024 to T-026 | Reference 18 108 Sm3/d. The screening design gives +4.4%. At this fidelity the compressor has spare capacity, and 60 bara arrival gives 19 071 Sm3/d, +5.3%, with the export compressor at 91% |

![Export oil for each trial](figures/trials.svg)

Recommended design from this exercise: T-026. Its cost is not modelled, and a larger trunkline is the main cost item.

## What the exercise shows

- **A local gain can be a system failure.** The lowest arrival pressure gave the most flow from the wells and was the worst design for the host.

  ![Use of each host limit at the reference and at 40 bara](figures/local.svg)
- **An unconverged run is not a result.** T-008 has status `unknown`. It cannot be the best design and it does not show that 63 bara is infeasible.
- **The screening optimum is not the verified optimum.** Screening found the direction. Verification moved the arrival pressure by 4 bar and reduced the gain from 6.1% to 5.3%.

  ![Gain at each fidelity](figures/fidelity.svg)
- **The record survives the agent's own mistakes.** One trial and four verification runs were wrong for reasons found later. They stay in the history, and decision events say why they do not count. Each trial carries the SHA-256 of the model file, which shows which of the three model revisions produced it.

## Open questions about the models

These were seen with NeqSim 3.31.0 and have not been investigated further.

- The verification fidelity gives a 27 to 28% lower tie-in rate than screening for the same design. Running the screening network at 90 °C instead of 60 °C changes the rate by only 2%, so temperature does not explain the difference. Neither level has been compared with field data.
- With adiabatic tubing the fluid reaches the wellhead at 94 °C from a 90 °C reservoir.
- The network solver did not converge at 63 bara arrival pressure in 100 iterations.

## Run it

```sh
python -m pip install neqsim==3.31.0
python examples/tie-in-engineering-history/tie_in_case.py '{"arrival_pressure_bara": 64}'
python plugins/neqsim-session/skills/neqsim-session/scripts/study_history.py check examples/tie-in-engineering-history/history.jsonl
```

To continue the study, add trials and decisions:

```sh
cd examples/tie-in-engineering-history
python trial.py "hypothesis" '{"choke_W4": 0.5}' --parent T-026 --fidelity verification
python trial.py --decide reject T-028 "rationale"
```

`python build_article.py` rebuilds the figures and `article.html` from the history. `tests/check_history.py` checks the hash chain and re-runs trial T-027 to confirm that the recorded numbers reproduce.

## Limitations

- One fluid for all new wells, linear inflow, a simplified choke equation and no artificial lift.
- Existing host production is a fixed feed that does not respond to arrival pressure.
- Compressors have a fixed polytropic efficiency and no performance maps or surge limits. Scrubber liquids are not recycled.
- No hydrate, wax, corrosion or slugging checks, and no cost model.
- The agent chose each trial by reasoning over earlier results. No optimisation algorithm was used, and the search is not exhaustive.
