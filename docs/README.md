# Vision and method

## Vision

The aim of `robotics-forecast` is to build an open, decision-relevant, and publicly falsifiable model of advanced robotics—covering capability, unit economics, deployment, supply chains, and wider scientific and economic impact.

Most robotics forecasting falls into either vendor hype (unconstrained exponential curves) or linear extrapolation (which misses regime shifts). This project takes four commitments to avoid both:

1. **Mechanistic, not purely extrapolative:** Forecasts are driven by physical, engineering and economic bottlenecks (dexterity, reliability, unit economics, component supply, capital cycles and policy), not just fitted trends.
2. **Radical epistemic transparency:** Every input is labelled `measured`, `estimated` or `guess`, traced to a primary source, and version-controlled. Anyone can change an assumption and see what moves.
3. **Publicly falsifiable:** Complex models earn credibility only by beating simpler baselines on historical backtests and by logging dated, resolvable predictions scored publicly with Brier scores and calibration checks.
4. **Decision-relevant:** Outputs focus on concrete questions—which tasks cross economic parity first, which bottlenecks bind when, and which early signals distinguish fast takeoff from a funding winter.

## General method

Work proceeds as a repeatable five-stage loop mapped to the repository layout:

1. **Model tasks and bottlenecks, not just form factors (`docs/`).**
   Focus on underlying capabilities (`MTBI`, dexterity, speed relative to humans, generalisation to unseen tasks) and constraints (payback period, integration cost, component ceilings, safety and regulation). Humanoids, mobile manipulators, fixed arms and lab robots then compete for the same task space.
2. **Anchor on empirical data and historical analogues (`data/`, `backtests/`).**
   Maintain primary-sourced time series for capability, cost, volume and supply chains. Backtest every model family on mature hardware and automation S-curves (industrial robots, solar PV, batteries, drones and lab automation) before trusting it on 2030–2035 forecasts.
3. **Run rival models and sensitivity analysis (`src/`, `assumptions.yaml`).**
   Maintain a ladder of competing models—a trend-line baseline, a supply/cost-constrained model (Wright's law without capability feedback), and a full causal model with data and capability loops. Use sensitivity analysis so research effort targets the few parameters that move the distribution.
4. **Log and score operational predictions (`forecasts/`).**
   Translate model outputs into resolvable questions across near-term (6–24 months, for fast calibration feedback), medium-term (2–5 years, for commercial inflection) and long-term (5–10 years, for macro impact) horizons. Keep `forecasts/predictions.csv` strictly append-only.
5. **Derive scenarios and invite external criticism (`scenarios/`).**
   Draw narrative scenarios directly from simulation regimes (such as a data flywheel, a component or tariff bottleneck, or a reliability plateau), each paired with measurable early-warning signs. Invite domain specialists to challenge assumptions through pull requests.

## North Star KPIs

A good forecasting metric must separate real-world capability and economic impact from lab demos.

### Existing metrics and their blind spots

| Domain | Existing metrics / benchmarks | What they capture well | Blind spot for forecasting |
|---|---|---|---|
| **Generalist capability** | **Physical Task Horizon** (Physical Intelligence, inspired by METR's Time Horizon) | Difficulty of multi-step physical tasks (measured by human teleoperation length at 50% progress) | 50% progress is far below commercial viability, and single-episode progress ignores drift over continuous shifts |
| **Deployment reliability** | **MTBI** (Mean Time Between Interventions) & **TPH** (Tasks per Hour) under continuous-run protocols | Speed–reliability trade-off during sustained back-to-back operation | Rarely reported on a common task suite across vendors |
| **Policy benchmarks** | **LIBERO**, **SimplerEnv**, **RoboCasa**, **BEHAVIOR**, **RoboArena**, **RoboDojo** | Reproducible model comparison (sim) and distributed real-world pairwise ranking (RoboArena) | Sim benchmarks saturate quickly; pairwise rankings do not directly give commercial reliability or cost |
| **Market adoption** | **IFR** installations, operational stock & robot density; **Counterpoint / IDC** humanoid shipments | Macro industrial scale and regional density | Shipment counts blur paid production deployments with R&D, demo and teleoperated units |
| **Self-driving labs (SDLs)** | **SDL Autonomy Levels** (hardware 0–3, software 0–5); **Acceleration & Enhancement Factors** | Degree of automation and active-learning speedup over manual/random baselines | Focus on narrow optimisation loops; under-report physical failure rates, assay bottlenecks and cost per experiment |

### Our North Star metrics

To bridge capability, economics and real-world scale, this project tracks two North Star triads plus leading bottleneck indicators. Units, scope and proxies for the V1 metrics are defined in the [causal model](causal-model.md#definitions), which takes precedence if the two documents differ.

#### 1. General-purpose robotics (factories and warehouses)

1. **Mean time between interventions (`MTBI`):** Mean operating hours between unplanned human interventions, on repeated work the robot is already set up to do. This is the model’s measure of capability. The **Reliable Autonomous Horizon (`H95`)** is derived from it: the longest unattended run completed with 95% probability. If interventions arrive at a constant rate, `H95 = −ln(0.95) × MTBI`, or about 5% of `MTBI`. An 8-hour run at 95% needs an `MTBI` of about 156 hours. Success on unseen tasks is a separate quantity and is not part of either metric.
2. **Cost per human-equivalent useful hour (US$/hr):** `(weekly robot cost + supervision + integration + rework) / (scheduled hours × uptime × relative speed × good-output share)`. Adoption accelerates when this crosses local fully loaded wages.
3. **Paid autonomous robot-hours per year:** Operating hours of factory and warehouse work that a customer pays for, less hours under teleoperation. This strips out R&D units, demos and hidden teleoperation from shipment totals.

`MTBI`, `H95` and paid autonomous robot-hours have no published series. They are estimated from [named proxies](causal-model.md#proxies-for-unpublished-variables).

**Required outputs of every model:** annual humanoid shipments (worldwide, all uses) and annual industrial robot installations (worldwide, as counted by the IFR). Rival models are [compared on these two series](causal-model.md#required-outputs), because simpler models do not predict the metrics above.

#### 2. Self-driving laboratories (autonomous science)

1. **Unattended campaign horizon (Lab MTBI):** Continuous closed-loop operation without human intervention—tracking regime shifts from *hours* → *overnight* → *weekend* → *multi-week*.
2. **Cost and wall-clock time per validated closed-loop experiment:** End-to-end cost and turnaround across *plan → synthesise/prepare → characterise → update model*, exposing when characterisation or reagents replace robot motion as the binding constraint.
3. **Validated experiments per week per researcher:** Measures the real leverage multiplier on human scientists, anchored to independently reproducible results rather than raw assay counts.

#### 3. Leading bottleneck indicators

* **Unit production cost at volume** (US$/robot, tracking Wright's law)
* **Binding component supply ceiling** (robots/year, e.g. harmonic reducers, roller screws, dexterous hands)
* **Supervision ratio** (human minutes spent intervening, teleoperating or monitoring, per robot operating hour)
* **Commercial payback period** (months to recover purchase price and integration from labour savings)

## Scientific research: self-driving laboratories and autonomous experiments

Autonomous science is a high-leverage domain for robotics forecasting because its economics and feedback loops differ from factories and warehouses:

* **Higher value per useful hour:** Factory robots compete with industrial wages; lab robots compete with researcher time plus the value of faster discovery. Payback thresholds are more forgiving, so labs may adopt flexible mobile manipulators earlier than low-margin logistics.
* **The long tail of wet-lab work:** Fixed lab automation (liquid handlers, high-throughput screening) already covers rigid, high-volume assays. General-purpose dexterous robots and mobile manipulators target high-mix, low-volume workflows—handling powders and glassware, and moving samples between existing analytical instruments built for humans.
* **Closed-loop discovery:** Rather than executing a fixed task, an AI planner proposes experiments, robots run them, instruments measure outcomes and the planner updates its model. The core output shifts from *units produced* to *validated experiments per week × information gain per experiment*.
* **Recursive feedback into robotics hardware:** Self-driving laboratories (SDLs) are not only a downstream market. Faster autonomous discovery of higher-energy-density batteries, stronger lightweight materials, better magnets and thermal materials feeds directly back into robot cost and performance.
* **Shifting bottlenecks:** As physical execution becomes cheaper and runs 24/7, bottlenecks migrate to characterisation and assay time, reagent supply, experimental reproducibility, safety and regulatory validation, and problem formulation. Modelling where the bottleneck moves next prevents unrealistic "infinite acceleration" forecasts.

### Planned integration

* **Version 1 (current):** Factories and warehouses (humanoids and mobile manipulators) to 2035, in China, the US and Europe. Europe includes the UK. See the [scope rules](causal-model.md#scope-of-v1).
* **Version 2 (autonomous science track):** Extend `docs/causal-model.md`, `data/observations.csv` and `forecasts/predictions.csv` to track the SDL North Star KPIs above alongside commercial R&D adoption. See the [proposed plan](self-driving-labs.md).
