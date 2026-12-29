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
   Focus on underlying capabilities (interventions per hour, dexterity, speed relative to humans, generalisation to unseen tasks) and constraints (payback period, integration cost, component ceilings, safety and regulation). Humanoids, mobile manipulators, fixed arms and lab robots then compete for the same task space.
2. **Anchor on empirical data and historical analogues (`data/`, `backtests/`).**
   Maintain primary-sourced time series for capability, cost, volume and supply chains. Backtest every model family on mature hardware and automation S-curves (industrial robots, solar PV, batteries, drones and lab automation) before trusting it on 2030–2035 forecasts.
3. **Run rival models and sensitivity analysis (`src/`, `assumptions.yaml`).**
   Maintain a ladder of competing models—a trend-line baseline, a supply/cost-constrained model (Wright's law without capability feedback), and a full causal model with data and capability loops. Use sensitivity analysis so research effort targets the few parameters that move the distribution.
4. **Log and score operational predictions (`forecasts/`).**
   Translate model outputs into resolvable questions across near-term (6–24 months, for fast calibration feedback), medium-term (2–5 years, for commercial inflection) and long-term (5–10 years, for macro impact) horizons. Keep `forecasts/predictions.csv` strictly append-only.
5. **Derive scenarios and invite external criticism (`scenarios/`).**
   Draw narrative scenarios directly from simulation regimes (such as a data flywheel, a component or tariff bottleneck, or a reliability plateau), each paired with measurable early-warning signs. Invite domain specialists to challenge assumptions through pull requests.

## Scientific research: self-driving laboratories and autonomous experiments

Autonomous science is a high-leverage domain for robotics forecasting because its economics and feedback loops differ from factories and warehouses:

* **Higher value per useful hour:** Factory robots compete with industrial wages; lab robots compete with researcher time plus the value of faster discovery. Payback thresholds are more forgiving, so labs may adopt flexible mobile manipulators earlier than low-margin logistics.
* **The long tail of wet-lab work:** Fixed lab automation (liquid handlers, high-throughput screening) already covers rigid, high-volume assays. General-purpose dexterous robots and mobile manipulators target high-mix, low-volume workflows—handling powders and glassware, and moving samples between existing analytical instruments built for humans.
* **Closed-loop discovery:** Rather than executing a fixed task, an AI planner proposes experiments, robots run them, instruments measure outcomes and the planner updates its model. The core output shifts from *units produced* to *validated experiments per week × information gain per experiment*.
* **Recursive feedback into robotics hardware:** Self-driving laboratories (SDLs) are not only a downstream market. Faster autonomous discovery of higher-energy-density batteries, stronger lightweight materials, better magnets and thermal materials feeds directly back into robot cost and performance.
* **Shifting bottlenecks:** As physical execution becomes cheaper and runs 24/7, bottlenecks migrate to characterisation and assay time, reagent supply, experimental reproducibility, safety and regulatory validation, and problem formulation. Modelling where the bottleneck moves next prevents unrealistic "infinite acceleration" forecasts.

### Planned integration

* **Version 1 (current):** Factories and warehouses (humanoids and mobile manipulators) to 2035.
* **Version 2 (autonomous science track):** Extend `docs/causal-model.md`, `data/observations.csv` and `forecasts/predictions.csv` to track SDL metrics—unattended autonomy horizon (hours between interventions), cost per experiment, protocol breadth (liquid vs. solid and multi-step synthesis), characterisation bottlenecks, and commercial R&D adoption.
