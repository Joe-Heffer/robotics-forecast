# Causal model

These are working definitions for version 1 (V1), to be refined as better sources turn up. A first version is implemented in `src/robotics_forecast/causal.py`. See [how it works](#implementation) and [what it shows](causal-results.md). The [decision record](decision-record.md) says which model supplies each published forecast.

```mermaid
flowchart LR
    A[AI progress: compute, algorithms] --> C[Capability: MTBI]
    D[Deployment data] --> C
    C --> E[Cost per useful hour]
    P[Production cost] --> E
    W[Wages, shifts, supervision] --> E
    E --> M[V1 demand]
    M --> O[Robots for V1 uses]
    S[Supply: factories, components] --> O
    K[Capital] --> S
    K --> A
    R[Policy: trade, safety] --> M
    R --> S
    O --> D
    O --> P
    O --> K
    O --> T[Annual humanoid shipments]
    X[Humanoids for other uses and regions] --> T
```

Robots delivered for V1 uses each year are the lower of demand and supply in each region. Supply means robots available to buyers in that region, wherever they were made.

## Scope of V1

| Boundary | Rule |
|---|---|
| Period | Calendar years 2026 to 2035 |
| Uses | Paid work in factories and warehouses. Research, education, entertainment, reception, retail, homes and data collection are other uses. |
| China | Mainland China. Hong Kong, Macau and Taiwan are excluded. |
| US | The United States only. IFR totals for “the Americas” also include other countries. |
| Europe | The IFR’s Europe grouping. It includes the UK, Switzerland, Norway, Türkiye and Russia as well as the EU. |
| Region of a robot | Where it is installed. Where it was made matters only to supply and trade. |

Figures published for the EU alone must be labelled as such and cannot be used as Europe without an adjustment. The IFR grouping is taken from the [contents of World Robotics 2025](https://ifr.org/img/worldrobotics/Contents_WR_2025_Industrial_Robots.pdf).

### Robot types

| Type | Rule |
|---|---|
| Humanoid | Two arms on an upright torso, on legs or wheels. Record legged and wheeled humanoids separately where the source allows. |
| Mobile manipulator | Any other robot that moves itself around and has at least one arm. This includes one-armed robots, and two arms fixed directly to a vehicle or lift with no torso. |
| Fixed arm | An industrial robot that does not move itself around. |

Each robot has one type. The torso separates a humanoid from a two-armed mobile manipulator, and having wheels does not.

Wheeled humanoids are included to stay close to the shipment data. Counterpoint does not publish its definition of a humanoid. It ranks [Galbot](https://counterpointresearch.com/en/insights/global-humanoid-robot-shipments-soar-nearly-300-percent-yoy-in-h1-2026), whose S1 is a wheeled two-armed robot, among the largest vendors, which suggests that wheeled models count. If Counterpoint publishes a definition that differs from this one, use Counterpoint’s for the shipment output and record the difference here.

## Required outputs

Every model, including the baseline, must report these two series for each calendar year. They are the common ground on which rival models are compared.

| Output | Definition | Unit | Source that settles it |
|---|---|---|---|
| **Annual humanoid shipments** | Humanoids shipped worldwide, for all uses | robots per year | Counterpoint’s global tracker, or IDC if Counterpoint stops publishing |
| **Annual industrial robot installations** | Industrial robots installed worldwide, as counted by the IFR | robots per year | IFR *World Robotics* |

The baseline runs both series to 2035. The IFR’s own forecast stops at 2029, so industrial figures after that are extrapolation.

**Do not add the two series together.** They can overlap. The IFR [counts the arm of a mobile manipulator](https://ifr.org/img/worldrobotics/Definition_Service_Robots_2026.pdf) as an industrial robot and its platform as a service robot. How it counts humanoids has not been established.

**Series a model does not explain.** A model may copy a required series from the baseline if it says so. A copied series is a tie with the baseline and is no evidence for the model.

### From V1 to total shipments

V1 covers part of the humanoid market, so its result needs two further terms:

```text
annual humanoid shipments = humanoids for V1 uses in China, the US and Europe
                          + humanoids for V1 uses in the rest of the world
                          + humanoids for other uses worldwide
```

Only this total may be compared with Counterpoint. Mobile manipulators delivered for V1 uses are reported separately and are left out of it.

The other terms are large. Counterpoint put intelligent manufacturing at 13% and warehousing and logistics at 5% of [humanoid shipments in the first half of 2026](https://counterpointresearch.com/en/insights/global-humanoid-robot-shipments-soar-nearly-300-percent-yoy-in-h1-2026). About 82% therefore went to uses outside V1. The published split has no regional breakdown by use.

## Definitions

“Week” means an average week over the robot’s service life. Money is in constant 2026 US dollars at market exchange rates.

### Hours

| Variable | Definition | Unit |
|---|---|---|
| Scheduled hours | Time the site plans for the robot to work, whether or not it does | hours per week |
| Uptime | Operating hours / scheduled hours. Faults, waiting for help, charging and maintenance within the schedule all reduce it. | share, 0 to 1 |
| Operating hours | Scheduled hours × uptime. Time spent attempting the task, including attempts that fail. | hours per week |

### Model variables

Unless stated otherwise, each variable is set by region, robot type and task group, and is an average over a calendar year.

| Variable | Definition | Unit | Time basis | Observable proxy |
|---|---|---|---|---|
| Capability (`MTBI`) | Mean operating hours between human interventions. **This is the model state.** | hours | Operating hours | None published as a series. See [proxies](#proxies-for-unpublished-variables). |
| Interventions per hour | 1 / `MTBI` | per hour | Operating hours | As `MTBI` |
| `H95` | Longest unattended run of repeated work completed with 95% probability. Derived from `MTBI`. | hours | Operating hours | None published. See [proxies](#proxies-for-unpublished-variables). |
| Relative speed | Attempts per operating hour / a worker’s attempts per paid hour on the same task | ratio | Operating hours | Vendor and customer cycle times; sparse |
| Good-output share | Share of the robot’s attempts that are right first time / the worker’s share | ratio | Per attempt | Vendor accuracy claims; sparse |
| Supervision ratio | Human minutes spent intervening, teleoperating or monitoring | minutes per robot operating hour | Operating hours | None published as a series |
| Cost per useful hour | See [the formula](#cost-per-human-equivalent-useful-hour) | US$ per human-equivalent hour | Weekly average over service life | One published estimate for a rented robot |
| Payback period | (Purchase price + integration) / monthly saving against the labour replaced | months | From first scheduled use | Vendor claims; sparse |
| Demand | Robots buyers would order for tasks where payback is within their limit, after adoption delay | robots per year | Calendar year | None. Shipments show demand only when supply is not binding. |
| Supply | Lowest of factory capacity and each component ceiling | robots per year | Calendar year | Epoch AI estimate of reducer capacity |
| Production cost | Maker’s cost per robot, falling with cumulative output (Wright’s law), as a distribution | US$ per robot | Calendar-year average | List prices, which include margin; short history |
| Humanoids for other uses | Humanoids shipped worldwide for uses outside V1 | robots per year | Calendar year | Counterpoint shipments by application |
| Paid autonomous robot-hours | Operating hours of robots doing V1 work that a customer pays for, less hours under teleoperation | hours per year | Calendar year | None published. See [proxies](#proxies-for-unpublished-variables). |

**Intervention** means any unplanned human action needed for the robot to carry on or to correct its work, on site or remote. Planned charging, maintenance and changeovers do not count.

**Paid** means that a customer outside the maker’s own group pays for the robot or its work, and the robot’s output is used. Pilots count if they meet both tests. Demonstrations and data collection do not.

### `MTBI` and `H95`

The model tracks `MTBI` and derives `H95`. `MTBI` feeds supervision cost and uptime directly, and can be estimated from counts of interventions and hours.

V1 assumes that interventions arrive at a constant rate, so that the time between them is exponentially distributed:

```text
P(no intervention for t hours) = exp(−t / MTBI)
H95 = −ln(0.95) × MTBI ≈ 0.051 × MTBI
```

| Target | `MTBI` needed |
|---|---|
| 1 hour at 95% | 19.5 hours |
| 8-hour shift at 95% | 156 hours |
| 24 hours at 95% | 468 hours |

The run lengths are operating hours. An 8-hour schedule at 80% uptime contains 6.4 operating hours.

The constant rate is a simplification. If failures cluster soon after a start or changeover, `H95` is shorter than this for the same `MTBI`. If they come mostly from wear or drift late in a run, it is longer. Replace the assumption if data on the times between interventions show a different pattern.

`H95` covers repeated work of a kind the robot is already set up to do, because that is what factories mostly buy. It says nothing about unseen tasks. **Generalisation** is a separate quantity: the success rate on unseen tasks with no task-specific training. It is not a V1 model variable. Independent tests, as in forecasts F17 and F18, are its proxy.

A success rate per attempt cannot be converted to `MTBI` without the number of attempts per hour and the share of failures that need a human.

### Cost per human-equivalent useful hour

```text
                 weekly robot cost + supervision + integration + rework
cost = ----------------------------------------------------------------------------
       scheduled hours × uptime × relative speed × good-output share
```

The result is the cost of matching the good output of one paid hour of human work, so it can be compared with a fully loaded hourly wage.

* **Hours:** the formula uses scheduled hours. If a source reports operating hours, leave out uptime, because it has already been applied. Multiplying operating hours by uptime counts downtime twice.
* **Weekly robot cost:** purchase price and financing spread over service life, plus maintenance and energy, or the rental fee.
* **Supervision:** supervision ratio / 60 × operating hours × the supervisor’s loaded hourly wage. The wait for help is in uptime. The helper’s time is here. These are two separate losses.
* **Integration:** one-off set-up cost spread over service life. The model takes a US figure and scales it by region (`integration_cost_factor`).
* **Failed tasks:** the lost output is in the good-output share. Scrap and the labour to put failures right are in rework. Time already counted as supervision must not be repeated in rework.

### Proxies for unpublished variables

Paid autonomous robot-hours and `H95` have no published series. Use these proxies, label the results `estimated` or `guess`, and never present them as measurements.

| Variable | Proxy | Main weakness |
|---|---|---|
| `MTBI` and `H95` | Interventions and operating hours in customer or vendor deployment reports: `MTBI` = hours / interventions, then `H95` as above | Vendors publish good results. Definitions of an intervention differ. |
| `MTBI` and `H95`, where no interventions occurred | A lower bound. With no interventions in *T* hours, `MTBI` is above *T* / 3 with 95% confidence. | One long run may be the best of many |
| Paid autonomous robot-hours | Counterpoint’s manufacturing and logistics shipments, accumulated into a fleet × share doing paid work × operating hours a year × (1 − teleoperated share) | Only the first term is published. Many units are in trials. Mobile manipulators need a separate count. |
| Paid autonomous robot-hours, as a check | Cumulative operating hours announced by vendors, such as Agility’s [65,000 hours for Digit 4](https://www.robotics247.com/article/agility-robotics-debuts-digit-5-humanoid-robot-for-cooperatively-safe-work-at-scale) | Cumulative, unaudited, and may include unpaid or supervised hours |

### Variables with no direct observation

These have no published series, so the model must treat them as uncertain inputs or unverified outputs:

* `MTBI`, interventions per hour and `H95` (proxies above)
* Paid autonomous robot-hours (proxies above)
* Supervision ratio (no usable proxy identified)
* Demand when supply is binding (no proxy)
* Humanoids for V1 uses by region (no proxy; the use split is global)

## Implementation

The model steps through 2026 to 2035 for 50,000 random runs. 2026 deliveries of mobile robots are set to observed or estimated figures, and later years are simulated. It covers three regions, three robot types and four task groups: tote handling, palletising, machine tending, and kitting and assembly. Every input is in the `causal` section of `assumptions.yaml`.

| Link | Equation used | Main simplification |
|---|---|---|
| Capability | `MTBI` grows by a yearly multiple for AI progress and by cumulative robot-hours to a power, and slows towards a ceiling | One trend stands for compute, algorithms and simulation. The ceiling gives a reliability plateau. |
| Supervision | Minutes per intervention / `MTBI`, plus watching time that falls as `MTBI` rises | No published data on watching time |
| Cost and payback | [The formula above](#cost-per-human-equivalent-useful-hour) | Speed rises towards a limit. Fixed arms do not improve. |
| Competition | Buyers invest if payback is within their limit. Types share each task by cost, and shares never exceed the work available. | Displaced workers’ wages do not respond |
| Adoption | Bass model: a share of the remaining gap closes each year, and faster as peers adopt. Pilots continue at the 2026 rate and follow funding. | One pace for all regions and tasks |
| Production cost | Wright’s law above a floor, with some learning shared between humanoids and mobile manipulators | No separate curves for components. A [time trend](cost-time-trend.md) can take part of the fall, and is off by default. |
| Assembly | Capacity in China, the US, Europe, South Korea and Japan. Buyers choose makers by landed cost and a fixed preference. | South Korea and Japan make robots but do not buy them. Their low preference keeps first-choice orders near their share of output. |
| Components | Worldwide ceilings for reducers, roller screws, hands and motors, shared with humanoids for other uses | Batteries and sensors are left out because [their ceilings are far off](empirical-data.md#supply-ceilings-and-shared-vs-dedicated-capacity). Chips are left out for want of data. Parts cannot be substituted |
| New capacity | Makers project recent order growth over a lead time of one year for assembly and two for components, with a yearly growth limit | Capacity never closes |
| Capital | One random slump by default. `--capital loop` makes funding respond to growth in shipments. | See [results](causal-results.md#what-each-part-adds) |
| Policy | Tariffs, a possible Section 232 tariff, import bans, Chinese export controls on components, purchase subsidies and the year humanoids are certified to work near people | Tariffs on components are left out, because [they change little](causal-results.md#what-each-part-adds). China’s share of components is constant. |

Fixed arms are not held back by supply, because their industry is large and mature. The fixed arms the model reports are those bought for the four task groups. They are not comparable with IFR totals.

**Industrial installations are copied from the baseline.** The causal model does not explain them, so on that series it ties with the trend line and gains no credit.

**Export controls** reserve China’s share of each component for makers in China. Makers in other countries can then build only as many robots as the rest of the world’s components allow. Orders they cannot fill pass to Chinese factories, unless robots made in China are barred.

`parity` lists the first year in which each robot type pays back within 24 months in at least half of runs, by region and task. `compare` changes one part at a time. `--supply-only` keeps costs and supply limits, holds capability at its 2026 level and holds funding constant.

### Links by year

`src/robotics_forecast/links.py` lists each link with its cause, effect and delay in years. `tests/test_links.py` changes one input at a time in paired runs and checks that:

* nothing moves unless a chain of links reaches it, or before the first year in which one can
* effects have the expected direction
* every arrow in the diagram has a link in the code

For example, wages cannot change `MTBI` in the same year, or in any year with the data loop off. The tests show that the code matches the list. They do not show that the diagram is right. Where two routes join the same variables, they cannot tell which one carried the effect.

The code has some links that the diagram leaves out for clarity:

* Funding changes demand, through pilots and humanoids for other uses.
* Production cost changes demand for other uses.
* Humanoids for other uses compete with V1 robots for factories and parts, and add to cumulative output and deployment data.
* Robots already in use speed up adoption.

## Feedback loops

1. **Data:** more robots deployed gives more data, which improves capability and raises demand.
2. **Cost:** more output lowers cost, which raises demand.
3. **Capital:** growth attracts funding, which expands supply. This can reverse in a slump.

Humanoids sold for other uses also add to cumulative output, and may add to deployment data.

## Rival models

* The trend-line baseline in `src/robotics_forecast/baseline.py`.
* The causal model without the data loop (`--off data`).
* The causal model with costs and supply limits only (`--supply-only`).
* The full causal model.

All are compared on the two [required outputs](#required-outputs). The [decision rule](decision-rule.md) sets the test for replacing a simpler model, `robotics-forecast tournament` applies it, and the [decision record](decision-record.md) gives the result.

## Open questions

* *Can capability be estimated from published success rates, given the differences between tests?* **No, not reliably.** See [capability-benchmarks.md](capability-benchmarks.md) and [`data/capability_benchmarks.csv`](../data/capability_benchmarks.csv). The model uses direct `MTBI` anchors with wide priors.
* *Which regional figures exist for China, the US and Europe on the boundaries above?* Documented in [empirical-data.md](empirical-data.md) and [`data/README.md`](../data/README.md): BLS ECEC/OEWS (US), Eurostat EU-27 adjusted for IFR Europe (`eu` and `europe` kept separate), and China NBS production wages / National Economic Census density.
* Does Counterpoint count wheeled humanoids, and does the IFR count humanoids as industrial robots? *(Still open — Counterpoint ranks wheeled vendors such as Galbot without publishing a formal rule; IFR has not published a formal humanoid classification rule.)*

## Roadmap

1. Agree this diagram. The working definitions are above.
2. Source the dataset, including component supply, regional figures and wages. A first empirical foundation is in [`data/`](../data/README.md) ([empirical-data.md](empirical-data.md), [capability-benchmarks.md](capability-benchmarks.md)).
3. Implement unit economics, then supply, demand and capability. A first version is done.
4. Backtest on industrial robots, solar, batteries and drones. Run sensitivity analysis. A first version is [done](backtest-results.md).
5. Write [scenarios](../scenarios/README.md) and ask for [outside criticism](../CONTRIBUTING.md). A first version is done.

## Version 2: Self-driving laboratories (autonomous science)

Implemented in `src/robotics_forecast/sdl.py` under the `sdl:` section of `assumptions.yaml` (keeping V1 baseline and causal inputs unchanged). See [observations, metrics, gate results and forecasts](self-driving-labs.md).

```mermaid
flowchart LR
    P[Plan: AI planner] --> S[Prepare: robots & sample prep]
    S --> C[Characterise: analytical tools]
    C --> U[Update: model & validation]
    U --> P
    R[Reagents & precursors] -. ceiling .-> S
    Q[Reproducibility / survival rate] -. yield loss .-> E
    G[Safety & regulation] -. ceiling .-> U
    U --> E[Validated E1 exps/wk & ROI]
    E --> A[Commercial & national-lab SDL cells]
    A --> D[Cumulative battery & materials discoveries]
    D -- "lab-to-fab delay (3-7 yrs)" --> H[V1 hardware boost: availability, life, speed, cost floor, MTBI ceiling]
```

Throughput per SDL cell is the lowest of six limits. Four are the stages `plan`, `prepare`, `characterise` and `update`, each multiplied by uptime (after unplanned interventions and planned restocking). The other two, `reagents` and `regulation`, come from outside the cell, so downtime does not lower them. Validated throughput is this figure multiplied by `survival_rate`. Reproducibility is therefore a loss of yield and is never reported as the binding limit. Physical execution scales faster than analysis, so the binding limit moves downstream and stops throughput from growing without bound.

The optional `HardwareBoost` hook in `src/robotics_forecast/causal.py` lets `robotics-forecast sdl --coupled` and `robotics-forecast sdl --gate-test` measure how much lagged hardware breakthroughs in batteries, magnets and lightweight materials move V1 robotics deployment to 2035. When `hardware_boost` is omitted, V1 behaves identically to before.
