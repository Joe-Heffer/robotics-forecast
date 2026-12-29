# Backtest results

Run on 29 December 2026 with seed 42. Reproduce with `robotics-forecast tournament`, `backtest` and `sensitivity --fixed`. CI adds the same reports to the summary of each run.

## Main findings

* **The full causal model is still untested.** No past series has interventions, supervision or robot data. It cannot win any comparison here.
* **Its supply limits help on past volumes, mainly for running totals.** Rung 2 won at 1, 3 and 8 years. At 5 years it cut the error by 25% but won only two of four domains, so no change stays.
* **On industrial robots, supply limits add almost nothing.** Rung 2 is 0% to 2% better than the trend line. This is the only robot series with a past to test, so it is the most relevant result.
* **The trend line overshoots when growth stops.** It was far too high for fuel-cell cars and solar thermal power. For volumes it does not beat no change by the required 10% at any horizon.
* **Intervals are too narrow.** At 5 years, the trend line’s 80% interval held the outcome in 12% of solar capacity forecasts and 27% for solar thermal power, against 93% for industrial robots.

## Which model is best supported

Error is CRPS on the logarithm of the outcome, averaged so that each domain counts equally. The [rule](decision-rule.md) was committed before the harness was written.

| Output | 1 year | 3 years | 5 years | 8 years |
|---|---|---|---|---|
| Volumes | Cost and supply | Cost and supply | No change | Cost and supply |
| Costs | Trend line | Trend line | Cost and supply | Cost and supply |

The [decision record](decision-record.md) says how this sets the published forecasts.

### Limits of these results

* **Few independent tests.** Forecast windows overlap. The 8-year volume result rests on 8 separate windows, and the 8-year cost result on 6.
* **Running totals favour rung 2.** Three of the four volume series are totals or fleets. A trend on a total compounds, while a supply limit caps what is added each year. Humanoid shipments are yearly sales, not a total. In a check made after seeing the results, solar was rescored on yearly additions. Rung 2 was then 10% worse than the trend line at 1 year and 10% to 21% better at 3 to 8 years.
* **The trend line tested here is not the published one.** It has the same form, but its growth comes from the past ten years. The published version uses judgement and slows over time.
* **Hindsight.** Solar, battery and sequencing figures are revised versions. The ranges tested in rung 2 were set in 2026.
* **Untested parts.** Payback, competition between robot types, adoption and policy have no test here.

## Correcting the ranges

The cost and supply model’s own 80% ranges held 37% to 63% of outcomes. The table gives the range that would have held 80%, with equal weight for each domain. The last column is the fair test, because it checks each domain against a range set only by the others.

| Years ahead | Domains | Model’s own range held | Range needed each side of the median | Held, when set by the other domains |
|---|---|---|---|---|
| 1 | 4 | 63% | ×/÷ 1.2 | 77% |
| 3 | 4 | 53% | ×/÷ 1.5 | 83% |
| 5 | 4 | 37% | ×/÷ 2.1 | 72% |
| 8 | 3 | 44% | ×/÷ 4.3 | 80% |

The published humanoid forecast is now at least this wide on each side of its median (`src/robotics_forecast/calibration.py`). A test fails if the backtests stop matching the figures it uses. The full causal model is not widened, because it has no backtest.

* **Little changes before 2032.** The guessed inputs already give humanoids a wider range than the backtest version of the model has. In 2030 the top of the range rises from 428,000 to 447,000.
* **Later years widen a lot.** The 2035 range goes from 222,000–2,787,000 to 196,000–3,565,000.
* **It may still be too narrow.** Humanoids are growing faster than most of the series tested, and forecast windows overlap.

## Published forecasts

| Series | Forecaster | Forecasts | Vintages | Average error | No change | Too high |
|---|---|---|---|---|---|---|
| Industrial robots | IFR | 23 | 9 | 13% | 17% | 57% |
| US commercial drones | FAA | 11 | 5 | 9% | 31% | 0% |
| Solar panels | IEA scenario, 2010 | 3 | 1 | 83% | 97% | 0% |
| Solar thermal power | IEA scenario, 2010 | 3 | 1 | 177% | 84% | 100% |
| Fuel-cell cars | CARB survey of car makers | 13 | 8 | 129% | 79% | 100% |

* **The IFR does better than one vintage suggested.** Its 2022 forecasts lost to no change (12.8% against 7.4%). Over nine vintages it wins, 13% against 17%. The first target year in each vintage is partly over when the forecast appears, which helps it.
* **Makers’ plans are poor evidence.** Every projection built from car makers’ plans for fuel-cell cars was too high. Robot makers’ capacity plans deserve the same doubt.

## Learning rates

| Series | Fall in cost for each doubling (10%, 50%, 90%) |
|---|---|
| Solar modules, 1975–2025 | 23%, 27%, 31% |
| Battery packs, 2013–2025 | 17%, 23%, 28% |

The causal model assumes 5% to 25%, most likely 15%, for robots. Both series sit in or above the top of that range. They are two of the best-known successes, so they do not show that the robot range is too low. The battery figure uses electric car sales in place of battery output.

## Where the forward runs differ

Median humanoid shipments, in thousands. Distance from the trend line runs from 0 (same) to 1 (no overlap).

| Model | 2027 | 2030 | 2035 | Distance, 2030 |
|---|---|---|---|---|
| No change | 56 | 56 | 56 | 0.85 |
| Trend line | 96 | 292 | 968 | 0 |
| Cost and supply | 89 | 254 | 844 | 0.22 |
| Full causal | 87 | 244 | 964 | 0.24 |

Supply limits explain most of the gap. Removing them raises the 2030 median from 244 to 333. AI progress matters only by 2035 (844 to 1,032), and the data loop adds almost nothing. These runs show disagreement. They say nothing about which model is right.

## Which inputs to research first

The table shows the share of variance that would go if each input were known, averaged over humanoid shipments, paid robot-hours, US cost per useful hour and `MTBI`. These are all guesses or estimates.

| Rank | 2027 | 2030 | 2035 |
|---|---|---|---|
| 1 | `mtbi_2026` (45%) | `mtbi_2026` (20%) | `mtbi_annual_growth` (16%) |
| 2 | `annual_log_sd` (9%) | `mtbi_annual_growth` (17%) | `mtbi_ceiling` (13%) |
| 3 | `monitoring_half_mtbi` (7%) | `other_use_growth` (9%) | `other_use_growth` (10%) |
| 4 | `other_use_growth` (6%) | `monitoring_half_mtbi` (8%) | `mtbi_2026` (4%) |
| 5 | `scheduled_hours` (4%) | `annual_log_sd` (4%) | `adoption_external` (4%) |
| 6 | `mtbi_annual_growth` (3%) | `mtbi_ceiling` (4%) | `component_growth_limit` (3%) |
| 7 | `paid_share_2026` (2%) | `scheduled_hours` (3%) | `annual_log_sd` (3%) |
| 8 | `intervention_minutes` (2%) | `adoption_external` (2%) | `scheduled_hours` (3%) |
| 9 | `humanoid.slump` (2%) | `humanoid_cost_2026` (2%) | `monitoring_half_mtbi` (3%) |
| 10 | `mobile_manipulators_2026` (1%) | `integration_cost` (2%) | `humanoid_cost_2026` (3%) |

1. **Reliability (issue 10)** leads in every year. Logs of interventions and hours from working sites would help most.
2. **Shipments by use (issue 8)** come next. Growth outside factories and warehouses drives about 34% of the variance in 2035 shipments, and the data are fairly easy to get.
3. **Growth of parts makers (issue 13)** drives 11% of the variance in 2035 shipments.

For shipments alone, use `sensitivity --by shipments`. Reliability hardly matters there, because most humanoids go to other uses.

**Fixed inputs** have no range, so they cannot appear above. `other_use_growth_decay` was one until it was given a range (0.80 to 0.96, most likely 0.88), because moving it from 10% below to 10% above changed the 2035 shipment median by 87%. `good_output_share` (0.90 to 0.995, most likely 0.97) and `availability` (0.78 to 0.95, most likely 0.88) were given ranges for the same reason. The test on `good_output_share` lowered the 2035 US cost median by 46%, and the test on `availability` raised paid hours by 25%. Neither reaches the top ten above. Of those still fixed, `origin_cost` matters most for use. The same test on it lowers paid hours by 21% and raises US cost by 9%. `mtbi_task_factor` and `mtbi_type_factor` each raise `MTBI` by 10%.

Rankings depend on the range given to each guess. The `feasibility` ratings in the report are rough judgements.
